import { AggregationCursor, Collection, MongoClient, ObjectId } from "mongodb";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  mergeDuplicates,
  MongoTinyUrlStore,
  type TinyUrlDocument,
} from "../src/stores/mongoStore.js";

describe("MongoTinyUrlStore.connect", () => {
  const uri = "mongodb://fixture-user:fixture-secret@db.invalid/tinyurl";

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function mockClient() {
    const connect = vi.spyOn(MongoClient.prototype, "connect").mockImplementation(function (
      this: MongoClient,
    ) {
      return Promise.resolve(this);
    });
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
