import { describe, expect, it, vi } from "vitest";

import { loadConfig } from "../src/config.js";
import { _test } from "../src/server.js";

describe("createStoreWithRetry", () => {
  it("retries before succeeding", async () => {
    const config = {
      ...loadConfig(),
      mongoRetries: 3,
      mongoRetryDelayMs: 1,
      mongoUrl: "mongodb://fake",
    };
    const connectFn = vi
      .fn<(url: string) => Promise<unknown>>()
      .mockRejectedValueOnce(new Error("fail1"))
      .mockRejectedValueOnce(new Error("fail2"))
      .mockResolvedValue({ store: "ok" });

    const store = await _test.createStoreWithRetry(config, fakeLogger(), connectFn as never);
    expect(store.isMongo).toBe(true);
    expect(connectFn).toHaveBeenCalledTimes(3);
  });

  it("keeps credentials out of retry logs and the final error", async () => {
    const mongoUrl = "mongodb://fixture-user:fixture-secret@db.example.invalid/tinyurl";
    const config = {
      ...loadConfig(),
      mongoRetries: 2,
      mongoRetryDelayMs: 1,
      mongoUrl,
    };
    const error = Object.assign(new Error("Authentication failed for " + mongoUrl), {
      cause: { mongoUrl },
    });
    const connectFn = vi.fn<(url: string) => Promise<unknown>>().mockRejectedValue(error);
    const log = fakeLogger();

    await expect(_test.createStoreWithRetry(config, log, connectFn as never)).rejects.toThrow(
      /^Failed to connect to MongoDB after retries$/,
    );
    expect(connectFn).toHaveBeenCalledTimes(2);
    expect(connectFn.mock.calls).toEqual([[mongoUrl], [mongoUrl]]);
    expect(vi.mocked(log.error).mock.calls).toEqual([
      [{ attempt: 1, retries: 2 }, "Failed to connect to MongoDB"],
      [{ attempt: 2, retries: 2 }, "Failed to connect to MongoDB"],
    ]);
  });

  it("prioritizes the canonical MongoDB hostname over a saved legacy alias", async () => {
    const config = {
      ...loadConfig(),
      mongoRetries: 3,
      mongoRetryDelayMs: 1,
      mongoUrl: "mongodb://addon_local_mongodb:27017/tinyurl",
    };

    const connectFn = vi.fn<(url: string) => Promise<unknown>>().mockResolvedValue({ ok: true });

    const store = await _test.createStoreWithRetry(config, fakeLogger(), connectFn as never);
    expect(store.isMongo).toBe(true);
    expect(connectFn).toHaveBeenCalledWith("mongodb://local-mongodb:27017/tinyurl");
    expect(connectFn).toHaveBeenCalledTimes(1);
  });

  it("expands Mongo URLs with known fallbacks", () => {
    expect(_test.expandMongoUrls("mongodb://mongodb:27017/tinyurl")).toEqual([
      "mongodb://local-mongodb:27017/tinyurl",
      "mongodb://local-mongodb.local.hass.io:27017/tinyurl",
      "mongodb://addon_local_mongodb:27017/tinyurl",
      "mongodb://addon_mongodb:27017/tinyurl",
      "mongodb://mongodb:27017/tinyurl",
    ]);

    expect(
      _test.expandMongoUrls("mongodb://localhost:27017/tinyurl?retryWrites=false").slice(0, 2),
    ).toEqual([
      "mongodb://localhost:27017/tinyurl?retryWrites=false",
      "mongodb://local-mongodb:27017/tinyurl?retryWrites=false",
    ]);
  });

  it.each([
    "mongodb://fixture:p%40ss@addon_local_mongodb:27018/db?authSource=admin",
    "mongodb://fixture@local-mongodb/tinyurl",
    "mongodb://mongodb/tinyurl?authMechanism=MONGODB-X509",
    "mongodb://mongodb/tinyurl?appName=fixture?&AUTHSOURCE=admin",
    "mongodb://mongodb/tinyurl?tlsCertificateKeyFile=fixture.pem",
    "mongodb://mongodb/tinyurl?proxyUsername=fixture",
    "mongodb://db.example.invalid/tinyurl?authMechanismProperties=TOKEN:fixture",
  ])("keeps authenticated connections on the configured host", (url) => {
    expect(_test.expandMongoUrls(url)).toEqual([url]);
  });
});

function fakeLogger() {
  return {
    error: vi.fn(),
    info: vi.fn(),
    warn: vi.fn(),
    debug: vi.fn(),
    fatal: vi.fn(),
    trace: vi.fn(),
    child: vi.fn().mockReturnThis(),
  } as unknown as import("fastify").FastifyBaseLogger;
}
