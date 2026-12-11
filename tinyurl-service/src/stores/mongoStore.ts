import { Collection, MongoClient, ObjectId, WriteConcern } from "mongodb";

import { generateSlug } from "../slug.js";
import { TinyUrl, TinyUrlStore } from "../types.js";

const MAX_VISITS = 10;
const MAX_ATTEMPTS = 30;
const COLLECTION_NAME = "tinyurls";
const SERVER_SELECTION_TIMEOUT_MS = 3000;
const MIGRATION_WRITES = { writeConcern: new WriteConcern(1, undefined, true) };

type DedupeKey = "slug" | "target";

interface PendingDedupe {
  key: DedupeKey;
  value: string;
  ids: ObjectId[];
}

export interface TinyUrlDocument {
  _id?: ObjectId;
  slug: string;
  target: string;
  createdAt: Date;
  updatedAt: Date;
  visitCount: number;
  visits: Date[];
  lastVisitedAt?: Date;
  pendingDedupe?: PendingDedupe;
}

export class MongoTinyUrlStore implements TinyUrlStore {
  private constructor(
    private readonly client: MongoClient,
    private readonly collection: Collection<TinyUrlDocument>,
  ) {}

  static async connect(mongoUrl: string): Promise<MongoTinyUrlStore> {
    // Keep hostname fallback responsive. The driver default is 30 seconds,
    // which makes a stale saved add-on hostname dominate startup time.
    const client = new MongoClient(mongoUrl, {
      connectTimeoutMS: SERVER_SELECTION_TIMEOUT_MS,
      serverSelectionTimeoutMS: SERVER_SELECTION_TIMEOUT_MS,
    });
    try {
      await client.connect();
      const db = client.db();
      const collection = db.collection<TinyUrlDocument>(COLLECTION_NAME);
      await runMigrations(collection);
      return new MongoTinyUrlStore(client, collection);
    } catch (error) {
      try {
        await client.close();
      } catch {
        // Preserve the original initialization error if cleanup fails too.
      }
      throw error;
    }
  }

  async close(): Promise<void> {
    await this.client.close();
  }

  async create(target: string): Promise<TinyUrl> {
    const existing = await this.collection.findOne({ target });
    if (existing) {
      return this.serialize(existing);
    }

    const slug = await this.generateUniqueSlug();
    const now = new Date();
    const doc: TinyUrlDocument = {
      slug,
      target,
      createdAt: now,
      updatedAt: now,
      visitCount: 0,
      visits: [],
    };
    try {
      await this.collection.insertOne(doc);
      return this.serialize(doc);
    } catch (err) {
      // If a unique constraint was hit, return the existing record.
      const dup = await this.collection.findOne({ target });
      if (dup) {
        return this.serialize(dup);
      }
      throw err;
    }
  }

  async list(): Promise<TinyUrl[]> {
    const docs = await this.collection.find({}).sort({ createdAt: -1 }).toArray();
    return docs.map((doc) => this.serialize(doc));
  }

  async getByTarget(target: string): Promise<TinyUrl | null> {
    const doc = await this.collection.findOne({ target });
    return doc ? this.serialize(doc) : null;
  }

  async get(slug: string): Promise<TinyUrl | null> {
    const doc = await this.collection.findOne({ slug });
    return doc ? this.serialize(doc) : null;
  }

  async recordHit(slug: string, at: Date): Promise<TinyUrl | null> {
    const doc = await this.collection.findOneAndUpdate(
      { slug },
      {
        $inc: { visitCount: 1 },
        $set: { lastVisitedAt: at, updatedAt: at },
        $push: { visits: { $each: [at], $position: 0, $slice: MAX_VISITS } },
      },
      { returnDocument: "after" },
    );
    return doc ? this.serialize(doc as TinyUrlDocument) : null;
  }

  async reset(slug: string): Promise<TinyUrl | null> {
    const updatedAt = new Date();
    const doc = await this.collection.findOneAndUpdate(
      { slug },
      { $set: { visitCount: 0, visits: [], updatedAt }, $unset: { lastVisitedAt: "" } },
      { returnDocument: "after" },
    );
    return doc ? this.serialize(doc as TinyUrlDocument) : null;
  }

  async delete(slug: string): Promise<boolean> {
    const res = await this.collection.deleteOne({ slug });
    return res.deletedCount === 1;
  }

  private async generateUniqueSlug(): Promise<string> {
    for (let i = 0; i < MAX_ATTEMPTS; i += 1) {
      const candidate = generateSlug();
      const existing = await this.collection.findOne(
        { slug: candidate },
        { projection: { _id: 1 } },
      );
      if (!existing) {
        return candidate;
      }
    }
    throw new Error("Failed to generate unique slug after multiple attempts");
  }

  private serialize(doc: TinyUrlDocument): TinyUrl {
    return {
      slug: doc.slug,
      target: doc.target,
      createdAt: doc.createdAt,
      updatedAt: doc.updatedAt,
      visitCount: doc.visitCount ?? 0,
      visits: doc.visits ?? [],
      lastVisitedAt: doc.lastVisitedAt,
    };
  }
}

async function runMigrations(collection: Collection<TinyUrlDocument>) {
  // Resume an interrupted merge before scanning groups. Surviving duplicates
  // already contributed to the keeper's visit count.
  const pending = await collection
    .find({ pendingDedupe: { $exists: true } })
    .limit(2)
    .toArray();
  if (pending.length > 1) {
    throw new Error("TinyURL deduplication found multiple pending merges");
  }
  if (pending[0]) {
    await finishDedupe(collection, pending[0]);
  }

  await dedupeByKey(collection, "slug");
  await dedupeByKey(collection, "target");
  await Promise.all([
    collection.createIndex({ slug: 1 }, { unique: true, ...MIGRATION_WRITES }),
    collection.createIndex({ target: 1 }, { unique: true, ...MIGRATION_WRITES }),
  ]);
}

async function dedupeByKey(collection: Collection<TinyUrlDocument>, key: DedupeKey): Promise<void> {
  const duplicates = await collection
    .aggregate<{
      _id: string;
      ids: ObjectId[];
      count: number;
    }>([
      { $group: { _id: `$${key}`, ids: { $push: "$_id" }, count: { $sum: 1 } } },
      { $match: { count: { $gt: 1 } } },
    ])
    .toArray();

  for (const { _id: value, ids } of duplicates) {
    const docs = await collection.find({ _id: { $in: ids } }).toArray();
    if (
      typeof value !== "string" ||
      docs.length !== ids.length ||
      docs.some(
        (doc) => !(doc._id instanceof ObjectId) || doc[key] !== value || "pendingDedupe" in doc,
      )
    ) {
      throw new Error("TinyURL deduplication found an inconsistent group");
    }
    const { keep, removeIds } = mergeDuplicates(docs);
    const { _id, visitCount, visits, lastVisitedAt, createdAt, updatedAt } = keep;
    const pendingDedupe = { key, value, ids: removeIds };
    // Persist the merged values and their source IDs atomically before any delete.
    const result = await collection.updateOne(
      { _id, [key]: value, pendingDedupe: { $exists: false } },
      { $set: { visitCount, visits, lastVisitedAt, createdAt, updatedAt, pendingDedupe } },
      MIGRATION_WRITES,
    );
    if (!result.acknowledged || result.matchedCount !== 1) {
      throw new Error("TinyURL deduplication could not record the merge");
    }
    await finishDedupe(collection, { ...keep, pendingDedupe });
  }
}

async function finishDedupe(collection: Collection<TinyUrlDocument>, keeper: TinyUrlDocument) {
  const { _id: keeperId, pendingDedupe } = keeper;
  if (
    !(keeperId instanceof ObjectId) ||
    !pendingDedupe ||
    (pendingDedupe.key !== "slug" && pendingDedupe.key !== "target") ||
    typeof pendingDedupe.value !== "string" ||
    keeper[pendingDedupe.key] !== pendingDedupe.value ||
    !Array.isArray(pendingDedupe.ids) ||
    pendingDedupe.ids.length === 0 ||
    pendingDedupe.ids.some((id) => !(id instanceof ObjectId) || id.equals(keeperId)) ||
    new Set(pendingDedupe.ids.map((id) => id.toHexString())).size !== pendingDedupe.ids.length
  ) {
    throw new Error("TinyURL deduplication found an invalid pending merge");
  }

  const { key, value, ids } = pendingDedupe;
  const remaining = await collection.find({ _id: { $in: ids } }).toArray();
  if (remaining.some((doc) => doc[key] !== value || "pendingDedupe" in doc)) {
    throw new Error("TinyURL deduplication found unrelated records in a pending merge");
  }
  if (remaining.length > 0) {
    const result = await collection.deleteMany(
      { _id: { $in: ids }, [key]: value, pendingDedupe: { $exists: false } },
      MIGRATION_WRITES,
    );
    if (!result.acknowledged || result.deletedCount !== remaining.length) {
      throw new Error("TinyURL deduplication could not confirm duplicate deletion");
    }
  }

  const result = await collection.updateOne(
    { _id: keeperId, [key]: value, pendingDedupe },
    { $unset: { pendingDedupe: "" } },
    MIGRATION_WRITES,
  );
  if (!result.acknowledged || result.matchedCount !== 1) {
    throw new Error("TinyURL deduplication could not clear the pending merge");
  }
}

export function mergeDuplicates(docs: TinyUrlDocument[]): {
  keep: TinyUrlDocument;
  removeIds: ObjectId[];
} {
  if (!docs.length) {
    throw new Error("mergeDuplicates requires at least one document");
  }

  const sorted = [...docs].sort((a, b) => {
    const aTime = a.createdAt?.getTime() ?? 0;
    const bTime = b.createdAt?.getTime() ?? 0;
    return aTime - bTime;
  });

  const visits = docs
    .flatMap((d) => d.visits || [])
    .filter(Boolean)
    .sort((a, b) => b.getTime() - a.getTime())
    .slice(0, MAX_VISITS);

  const keepDoc = sorted[0];
  const visitCount = docs.reduce((acc, d) => acc + (d.visitCount || 0), 0);
  const lastVisitedAt = visits[0];
  const createdAt = sorted[0].createdAt ?? new Date();
  const updatedAt = new Date(
    Math.max(...docs.map((d) => (d.updatedAt ? d.updatedAt.getTime() : createdAt.getTime()))),
  );

  const merged: TinyUrlDocument = {
    ...keepDoc,
    visitCount,
    visits,
    lastVisitedAt,
    createdAt,
    updatedAt,
  };

  const removeIds = sorted
    .slice(1)
    .map((d) => d._id)
    .filter(Boolean) as ObjectId[];
  return { keep: merged, removeIds };
}
