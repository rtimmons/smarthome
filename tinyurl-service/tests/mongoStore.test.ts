import { AggregationCursor, Collection, type Db, FindCursor, MongoClient, ObjectId } from "mongodb";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  mergeDuplicates,
  MongoTinyUrlStore,
  type TinyUrlDocument,
} from "../src/stores/mongoStore.js";

const uri = "mongodb://fixture-user:fixture-secret@db.invalid/tinyurl";

afterEach(() => {
  vi.restoreAllMocks();
});

function mockConnect() {
  return vi.spyOn(MongoClient.prototype, "connect").mockImplementation(function (
    this: MongoClient,
  ) {
    return Promise.resolve(this);
  });
}

describe("MongoTinyUrlStore.connect", () => {
  function mockClient() {
    const connect = mockConnect();
    vi.spyOn(FindCursor.prototype, "toArray").mockResolvedValue([]);
    const close = vi.spyOn(MongoClient.prototype, "close").mockResolvedValue(undefined);
    const readDuplicates = vi.spyOn(AggregationCursor.prototype, "toArray").mockResolvedValue([]);
    const createIndex = vi
      .spyOn(Collection.prototype, "createIndex")
      .mockResolvedValue("fixture-index");
    return { connect, close, readDuplicates, createIndex };
  }

  it.each(["connect", "readDuplicates", "createIndex"] as const)(
    "closes the client when %s fails",
    async (operation) => {
      const client = mockClient();
      const failure = new Error("synthetic startup failure");
      client[operation].mockRejectedValueOnce(failure);

      await expect(MongoTinyUrlStore.connect(uri)).rejects.toBe(failure);
      expect(client.close).toHaveBeenCalledTimes(1);
    },
  );

  it("preserves the migration error when client cleanup fails", async () => {
    const client = mockClient();
    const failure = new Error("synthetic migration failure");
    client.createIndex.mockRejectedValueOnce(failure);
    client.close.mockRejectedValueOnce(new Error("synthetic cleanup failure"));

    await expect(MongoTinyUrlStore.connect(uri)).rejects.toBe(failure);
    expect(client.close).toHaveBeenCalledTimes(1);
  });

  it("keeps the client open until a successful store is closed", async () => {
    const client = mockClient();

    const store = await MongoTinyUrlStore.connect(uri);
    expect(client.close).not.toHaveBeenCalled();

    await store.close();
    expect(client.close).toHaveBeenCalledTimes(1);
  });
});

const baseDate = new Date("2024-01-01T00:00:00.000Z");

describe("mergeDuplicates", () => {
  it("merges visit counts, visits, and timestamps while keeping the first document", () => {
    const keepId = new ObjectId("111111111111111111111111");
    const removeId = new ObjectId("222222222222222222222222");
    const docs: TinyUrlDocument[] = [
      {
        _id: keepId,
        slug: "abc",
        target: "https://example.com",
        createdAt: baseDate,
        updatedAt: baseDate,
        visitCount: 2,
        visits: [new Date("2024-01-02T10:00:00Z")],
      },
      {
        _id: removeId,
        slug: "abc",
        target: "https://example.com",
        createdAt: new Date("2024-01-03T00:00:00Z"),
        updatedAt: new Date("2024-01-04T00:00:00Z"),
        visitCount: 5,
        visits: [new Date("2024-01-04T10:00:00Z"), new Date("2024-01-04T09:00:00Z")],
      },
    ];

    const { keep, removeIds } = mergeDuplicates(docs);
    expect(removeIds).toEqual([removeId]);
    expect(keep.visitCount).toBe(7);
    expect(keep.visits.map((d) => d.toISOString())).toEqual([
      "2024-01-04T10:00:00.000Z",
      "2024-01-04T09:00:00.000Z",
      "2024-01-02T10:00:00.000Z",
    ]);
    expect(keep.lastVisitedAt?.toISOString()).toBe("2024-01-04T10:00:00.000Z");
    expect(keep.createdAt.toISOString()).toBe(baseDate.toISOString());
    expect(keep.updatedAt.toISOString()).toBe("2024-01-04T00:00:00.000Z");
  });
});

type Phase =
  | "after keeper update"
  | "before deletion"
  | "after partial deletion"
  | "after full deletion"
  | "before marker clear"
  | "after marker clear";

type FixtureDocument = Omit<TinyUrlDocument, "pendingDedupe"> & {
  _id: ObjectId;
  pendingDedupe?: unknown;
};
type FixtureFilter = {
  _id?: ObjectId | { $in: ObjectId[] };
  slug?: string;
  target?: string;
  pendingDedupe?: unknown;
};

function visit(minute: number): Date {
  return new Date(Date.UTC(2024, 1, 1, 0, minute));
}

function mapping(id: number, slug: string, path: string): FixtureDocument {
  return {
    _id: new ObjectId(id.toString(16).padStart(24, "0")),
    slug,
    target: "https://example.invalid/" + path,
    createdAt: new Date(Date.UTC(2024, 0, id)),
    updatedAt: visit(id * 3),
    visitCount: id * 10,
    visits: [visit(id * 3), visit(id * 3 - 1), visit(id * 3 - 2)],
  };
}

function matches(doc: FixtureDocument, filter: FixtureFilter): boolean {
  const { _id, slug, target, pendingDedupe } = filter;
  if (
    _id &&
    !(_id instanceof ObjectId ? _id.equals(doc._id) : _id.$in.some((id) => id.equals(doc._id)))
  ) {
    return false;
  }
  if (
    (slug !== undefined && doc.slug !== slug) ||
    (target !== undefined && doc.target !== target)
  ) {
    return false;
  }
  if (pendingDedupe && typeof pendingDedupe === "object" && "$exists" in pendingDedupe) {
    const hasPendingDedupe = "pendingDedupe" in doc;
    return hasPendingDedupe === pendingDedupe.$exists;
  }
  return pendingDedupe === undefined || doc.pendingDedupe === pendingDedupe;
}

function mockMigrations(interruption?: Phase) {
  const keeper = mapping(1, "keepslug", "keep");
  const singleton = mapping(5, "singleton", "unrelated");
  const docs = [
    keeper,
    mapping(2, keeper.slug, "old-target-a"),
    mapping(3, keeper.slug, "old-target-b"),
    mapping(4, "targetdup", "keep"),
    singleton,
  ];
  const failure = new Error("synthetic interrupted migration");
  function interruptAt(phase: Phase) {
    if (interruption === phase) {
      interruption = undefined;
      throw failure;
    }
  }

  const collection = {
    aggregate: (pipeline: [{ $group: { _id: "$slug" | "$target" } }]) => {
      const key = pipeline[0].$group._id === "$slug" ? "slug" : "target";
      const groups = new Map<string, FixtureDocument[]>();
      for (const doc of docs) {
        const group = groups.get(doc[key]);
        if (group) group.push(doc);
        else groups.set(doc[key], [doc]);
      }
      return {
        toArray: () =>
          Promise.resolve(
            [...groups.entries()]
              .filter(([, members]) => members.length > 1)
              .map(([value, members]) => ({
                _id: value,
                ids: members.map((member) => member._id),
                count: members.length,
              })),
          ),
      };
    },
    find: (filter: FixtureFilter) => {
      const found = docs.filter((doc) => matches(doc, filter)).map((doc) => ({ ...doc }));
      return {
        limit: (count: number) => ({ toArray: () => Promise.resolve(found.slice(0, count)) }),
        toArray: () => Promise.resolve(found),
      };
    },
    updateOne: vi.fn(
      (
        filter: FixtureFilter,
        update: { $set?: Partial<FixtureDocument>; $unset?: { pendingDedupe: string } },
      ) => {
        const doc = docs.find((candidate) => matches(candidate, filter));
        if (doc && update.$set) {
          Object.assign(doc, update.$set);
          interruptAt("after keeper update");
        }
        if (doc && update.$unset) {
          interruptAt("before marker clear");
          delete doc.pendingDedupe;
          interruptAt("after marker clear");
        }
        return Promise.resolve({ acknowledged: true, matchedCount: doc ? 1 : 0 });
      },
    ),
    deleteMany: vi.fn((filter: FixtureFilter) => {
      interruptAt("before deletion");
      const matchesFilter = docs.filter((doc) => matches(doc, filter));
      for (const doc of matchesFilter) {
        docs.splice(docs.indexOf(doc), 1);
        interruptAt("after partial deletion");
      }
      interruptAt("after full deletion");
      return Promise.resolve({ acknowledged: true, deletedCount: matchesFilter.length });
    }),
    createIndex: vi.fn().mockResolvedValue("fixture-index"),
  };
  mockConnect();
  vi.spyOn(MongoClient.prototype, "close").mockResolvedValue(undefined);
  vi.spyOn(MongoClient.prototype, "db").mockReturnValue({
    collection: () => collection,
  } as unknown as Db);
  return { collection, docs, failure, keeper, singleton };
}

describe("TinyURL startup deduplication", () => {
  it.each<Phase>([
    "after keeper update",
    "before deletion",
    "after partial deletion",
    "after full deletion",
    "before marker clear",
    "after marker clear",
  ])("resumes exactly once after interruption %s", async (phase) => {
    const { collection, docs, failure, keeper, singleton } = mockMigrations(phase);
    const expectedSingleton = { ...singleton };

    await expect(MongoTinyUrlStore.connect(uri)).rejects.toBe(failure);
    expect(collection.createIndex).not.toHaveBeenCalled();

    const resumed = await MongoTinyUrlStore.connect(uri);
    await resumed.close();
    expect(docs).toEqual([
      {
        _id: keeper._id,
        slug: "keepslug",
        target: "https://example.invalid/keep",
        createdAt: new Date(Date.UTC(2024, 0, 1)),
        updatedAt: visit(12),
        visitCount: 100,
        visits: [12, 11, 10, 9, 8, 7, 6, 5, 4, 3].map(visit),
        lastVisitedAt: visit(12),
      },
      expectedSingleton,
    ]);
    expect(collection.createIndex.mock.calls).toEqual([
      [{ slug: 1 }, expect.objectContaining({ unique: true })],
      [{ target: 1 }, expect.objectContaining({ unique: true })],
    ]);

    const migratedDocs = docs.map((doc) => ({ ...doc }));
    vi.clearAllMocks();
    const restarted = await MongoTinyUrlStore.connect(uri);
    await restarted.close();
    expect(docs).toEqual(migratedDocs);
    expect(collection.updateOne).not.toHaveBeenCalled();
    expect(collection.deleteMany).not.toHaveBeenCalled();
  });

  it("retains the marker when MongoDB reports fewer deletions than expected", async () => {
    const { collection, docs, keeper } = mockMigrations();
    collection.deleteMany.mockResolvedValueOnce({ acknowledged: true, deletedCount: 0 });

    await expect(MongoTinyUrlStore.connect(uri)).rejects.toThrow(
      "could not confirm duplicate deletion",
    );
    expect(keeper.pendingDedupe).toBeDefined();
    expect(keeper.visitCount).toBe(60);
    expect(collection.createIndex).not.toHaveBeenCalled();

    const resumed = await MongoTinyUrlStore.connect(uri);
    await resumed.close();
    expect(keeper.pendingDedupe).toBeUndefined();
    expect(keeper.visitCount).toBe(100);
    expect(docs).toHaveLength(2);
  });

  it.each(["keeper", "unrelated", "wrong value", "bad IDs"] as const)(
    "refuses to delete with a malformed or stale marker (%s)",
    async (caseName) => {
      const { collection, docs, keeper, singleton } = mockMigrations();
      const otherDuplicate = docs[1];
      keeper.pendingDedupe = {
        key: "slug",
        value: caseName === "wrong value" ? "unexpected-slug" : keeper.slug,
        ids: {
          keeper: [keeper._id],
          unrelated: [otherDuplicate._id, singleton._id],
          "wrong value": [otherDuplicate._id],
          "bad IDs": [otherDuplicate._id.toHexString()],
        }[caseName],
      };
      const original = docs.map((doc) => ({ ...doc }));

      await expect(MongoTinyUrlStore.connect(uri)).rejects.toThrow(/deduplication/i);
      expect(collection.updateOne).not.toHaveBeenCalled();
      expect(collection.deleteMany).not.toHaveBeenCalled();
      expect(collection.createIndex).not.toHaveBeenCalled();
      expect(docs).toEqual(original);
    },
  );
});
