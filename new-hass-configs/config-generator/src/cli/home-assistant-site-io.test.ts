import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import * as vm from "vm";
import * as ts from "typescript";
import type * as HaClient from "./home-assistant-client";
import type * as HaCli from "./home-assistant";

type Site = "newark" | "lehigh";
type CommandCall = { command: string; args: string[]; input?: string };

// Compile the current sources, so these tests also work before `npm run build`.
// Production modules keep their guards; only the process/network boundary is
// replaced. The filesystem below performs real IO confined to one temp tree.
function compile(name: string): string {
  return ts.transpileModule(fs.readFileSync(path.join(__dirname, name), "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS },
  }).outputText;
}
const clientSource = compile("home-assistant-client.ts");
const cliSource = compile("home-assistant.ts");
const verifierSource = fs.readFileSync(
  path.resolve(__dirname, "../../../../tools/sites/home-assistant.cjs"), "utf8"
);

describe("site-aware Home Assistant client and inventory IO", () => {
  let root: string;

  beforeEach(() => {
    root = fs.mkdtempSync(path.join(os.tmpdir(), "ha-site-io-"));
  });
  afterEach(() => fs.rmSync(root, { recursive: true, force: true }));

  function fixture({
    site = "newark", commissioned = true, keyExists = true,
    env: extraEnv = {}, sshFailure = false,
  }: {
    site?: Site;
    commissioned?: boolean;
    keyExists?: boolean;
    env?: NodeJS.ProcessEnv;
    sshFailure?: boolean;
  } = {}) {
    const checkout = path.join(root, "checkout");
    const cwd = path.join(checkout, "new-hass-configs/config-generator");
    const state = path.join(root, "state");
    // Lehigh's successful path uses a hypothetical commissioned test context.
    const hostname = site === "newark" ? "hass.home.arpa" : "ha.lehigh.example";
    const ctx = {
      site,
      ha_commissioned: commissioned,
      ha_host: `root@${hostname}`,
      ha_server: `http://${hostname}:8123`,
      ha_ssh_identity: path.join(state, "tree", site === "newark"
        ? ".ssh/id_ed25519_codex_smarthome" : "sites/lehigh/ssh/id_ed25519"),
      inventory_root: path.join(state, "tree/sites", site, "inventory"),
    };
    if (keyExists) {
      fs.mkdirSync(path.dirname(ctx.ha_ssh_identity), { recursive: true });
      // This is deliberately not an SSH private key.
      fs.writeFileSync(ctx.ha_ssh_identity, "synthetic key existence marker\n", { mode: 0o600 });
    }
    const env: NodeJS.ProcessEnv = { SITE: site, SMARTHOME_STATE_DIR: state, ...extraEnv };
    const calls: CommandCall[] = [];
    const sockets: { url: string; messages: any[]; closed: boolean }[] = [];
    const devices = [{ id: `${site}-synthetic-device`, name: `Synthetic ${site} device` }];
    const entities = [{ entity_id: `switch.synthetic_${site}`, device_id: devices[0].id }];
    const states = [{ entity_id: entities[0].entity_id, state: "off", attributes: {} }];
    const accessToken = `synthetic-${site}-access-token`;
    const refreshToken = `synthetic-${site}-refresh-token`;
    const runner = path.join(checkout, "tools/sites/run");

    const childProcess = {
      execFileSync(command: string, args: string[], options: { input?: string } = {}) {
        calls.push({ command, args: [...args], input: options.input });
        if (command === "bash" && args[0] === runner && args[1] === "show") {
          return JSON.stringify(ctx);
        }
        if (command === "bash" && args[0] === runner && args[1] === "verify-ha-dns") return "";
        if (command === "ssh") {
          if (sshFailure) {
            // A token made available after the failure must not become a fallback.
            env.HASS_TOKEN = "synthetic-late-ambient-token";
            throw Object.assign(new Error("synthetic SSH failure"), {
              status: 255, stderr: "Permission denied (publickey).",
            });
          }
          return JSON.stringify({ data: {
            users: [{ id: "synthetic-owner", is_owner: true }],
            refresh_tokens: [{ user_id: "synthetic-owner", client_id: `${ctx.ha_server}/`, token: refreshToken }],
          } });
        }
        if (command === "curl") {
          if (args.includes(`${ctx.ha_server}/auth/token`)) return JSON.stringify({ access_token: accessToken });
          if (args.includes(`${ctx.ha_server}/api/states`)) return JSON.stringify(states);
          if (args.some(arg => arg.startsWith(`${ctx.ha_server}/api/states/`))) return `${JSON.stringify(states[0])}\n200`;
          if (args.includes(`${ctx.ha_server}/api/services/switch/turn_on`)) return JSON.stringify(states);
        }
        throw new Error(`Unexpected intercepted subprocess: ${command}`);
      },
    };

    class FixtureWebSocket {
      private listeners = new Map<string, (event: { data: string }) => void>();
      private record: typeof sockets[number];

      constructor(url: string) {
        this.record = { url, messages: [], closed: false };
        sockets.push(this.record);
        queueMicrotask(() => this.emit({ type: "auth_required" }));
      }
      addEventListener(type: string, listener: (event: { data: string }) => void) {
        this.listeners.set(type, listener);
      }
      send(raw: string) {
        const message = JSON.parse(raw);
        this.record.messages.push(message);
        queueMicrotask(() => {
          if (message.type === "auth") {
            this.emit({ type: message.access_token === accessToken ? "auth_ok" : "auth_invalid" });
          } else {
            const result = message.type === "config/device_registry/list" ? devices
              : message.type === "config/entity_registry/list" ? entities : undefined;
            this.emit({ id: message.id, success: result !== undefined, result });
          }
        });
      }
      private emit(message: unknown) {
        this.listeners.get("message")?.({ data: JSON.stringify(message) });
      }
      close() { this.record.closed = true; }
    }

    function confined(file: string): string {
      const resolved = path.resolve(cwd, file);
      if (!resolved.startsWith(`${root}${path.sep}`)) {
        throw new Error("Fixture filesystem access escaped its temporary directory");
      }
      return resolved;
    }
    const fixtureFs = {
      existsSync: (file: string) => fs.existsSync(confined(file)),
      realpathSync: (file: string) => fs.realpathSync(confined(file)),
      mkdirSync: (file: string, options: fs.MakeDirectoryOptions) => fs.mkdirSync(confined(file), options),
      writeFileSync: (file: string, value: string, options: fs.WriteFileOptions) => fs.writeFileSync(confined(file), value, options),
    };
    const fixturePath = { ...path, resolve: (...parts: string[]) => path.resolve(cwd, ...parts) };
    function dependency(name: string): unknown {
      if (["fs", "node:fs"].includes(name)) return fixtureFs;
      if (["path", "node:path"].includes(name)) return fixturePath;
      if (["child_process", "node:child_process"].includes(name)) return childProcess;
      throw new Error(`Unexpected fixture dependency: ${name}`);
    }
    function load(source: string, filename: string, requireDependency: (name: string) => unknown): any {
      const module = { exports: {} };
      const wrapper = vm.runInNewContext(
        `(function(exports, require, module, __filename, __dirname) {\n${source.replace(/^#!.*\n/, "")}\n})`,
        {
          process: { env, cwd: () => cwd, stdout: { write: () => true } },
          console: { log: () => {}, error: () => {} },
          WebSocket: FixtureWebSocket, setTimeout, clearTimeout,
        },
        { filename }
      );
      wrapper(module.exports, requireDependency, module, filename, path.dirname(filename));
      return module.exports;
    }
    const verifierPath = path.join(checkout, "tools/sites/home-assistant.cjs");
    const verifier = load(verifierSource, verifierPath, dependency);
    const client: typeof HaClient = load(clientSource, path.join(cwd, "src/cli/home-assistant-client.js"),
      name => name === verifierPath ? verifier : dependency(name));
    const cli: typeof HaCli = load(cliSource, path.join(cwd, "src/cli/home-assistant.js"),
      name => name === "./home-assistant-client" ? client : dependency(name));
    return {
      ctx, client, cli, calls, sockets, devices, entities, states, accessToken, refreshToken,
      options: { host: ctx.ha_host, server: ctx.ha_server },
    };
  }

  it("writes distinct private inventories for both sites and preserves legacy files", async () => {
    const legacy = ["device_inventory.json", "entity_inventory.json"].map(name =>
      path.join(root, "checkout/new-hass-configs", name));
    fs.mkdirSync(path.dirname(legacy[0]), { recursive: true });
    for (const file of legacy) fs.writeFileSync(file, `legacy synthetic ${path.basename(file)}\n`);
    const before = legacy.map(file => ({ content: fs.readFileSync(file), mtime: fs.statSync(file).mtimeMs }));

    const newark = fixture({ site: "newark" });
    const lehigh = fixture({ site: "lehigh" });
    const outputs: string[] = [];
    for (const f of [newark, lehigh]) {
      await f.cli.main(["inventory"]);
      for (const [name, expected] of [["device_inventory.json", f.devices], ["entity_inventory.json", f.entities]] as const) {
        const file = path.join(f.ctx.inventory_root, name);
        outputs.push(file);
        expect(JSON.parse(fs.readFileSync(file, "utf8"))).toEqual(expected);
        expect(fs.statSync(file).mode & 0o777).toBe(0o600);
      }
      expect(f.sockets.map(socket => socket.url)).toEqual([
        f.ctx.ha_server.replace("http:", "ws:") + "/api/websocket",
        f.ctx.ha_server.replace("http:", "ws:") + "/api/websocket",
      ]);
      expect(f.sockets.map(socket => socket.messages)).toEqual([
        [{ type: "auth", access_token: f.accessToken }, { id: 1, type: "config/device_registry/list" }],
        [{ type: "auth", access_token: f.accessToken }, { id: 1, type: "config/entity_registry/list" }],
      ]);
      expect(f.sockets.every(socket => socket.closed)).toBe(true);
    }
    expect(new Set(outputs).size).toBe(4);
    // Read Newark again after Lehigh has written its output.
    expect(JSON.parse(fs.readFileSync(outputs[0], "utf8"))).toEqual(newark.devices);
    expect(JSON.parse(fs.readFileSync(outputs[1], "utf8"))).toEqual(newark.entities);
    legacy.forEach((file, index) => {
      expect(fs.readFileSync(file)).toEqual(before[index].content);
      expect(fs.statSync(file).mtimeMs).toBe(before[index].mtime);
    });
  });

  it.each<Site>(["newark", "lehigh"])("uses only %s's hostname and dedicated identity in transport argv", site => {
    const f = fixture({ site });
    const token = f.client.getAccessToken(f.options);
    expect(token).toBe(f.accessToken);
    expect(f.client.fetchStates(f.options, token)).toEqual(f.states);
    expect(f.client.fetchState(f.options, token, "switch.synthetic/fixture")).toEqual(f.states[0]);
    expect(f.client.callService(f.options, token, "switch", "turn_on", { entity_id: f.entities[0].entity_id })).toEqual(f.states);

    const ssh = f.calls.filter(call => call.command === "ssh");
    expect(ssh).toHaveLength(1);
    expect(ssh[0].args).toEqual([
      "-i", f.ctx.ha_ssh_identity,
      "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
      "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=no",
      f.ctx.ha_host, "cat /config/.storage/auth",
    ]);
    const curl = f.calls.filter(call => call.command === "curl");
    expect(curl.map(call => call.args)).toEqual([
      ["-sS", "--max-time", "10", "-X", "POST", `${f.ctx.ha_server}/auth/token`, "-H",
        "Content-Type: application/x-www-form-urlencoded", "--data-binary", "@-"],
      ["-sS", "--max-time", "10", `${f.ctx.ha_server}/api/states`, "-H", "@-"],
      ["-sS", "--max-time", "10", "-o", "-", "-w", "\n%{http_code}",
        `${f.ctx.ha_server}/api/states/switch.synthetic%2Ffixture`, "-H", "@-"],
      ["-sS", "--max-time", "60", "-X", "POST", `${f.ctx.ha_server}/api/services/switch/turn_on`,
        "-H", "@-", "--data-binary", JSON.stringify({ entity_id: f.entities[0].entity_id })],
    ]);
    expect(curl[0].input).toBe(`grant_type=refresh_token&client_id=${encodeURIComponent(`${f.ctx.ha_server}/`)}&refresh_token=${f.refreshToken}`);
    for (const request of curl.slice(1)) {
      expect(request.input).toBe(`Authorization: Bearer ${token}\nContent-Type: application/json\n`);
    }
    for (const call of f.calls) {
      expect(call.args.join(" ")).not.toContain(token);
      expect(call.args.join(" ")).not.toContain(f.refreshToken);
    }
    expect(f.calls.filter(call => call.command === "bash").map(call => call.args[1])).toEqual(["show", "verify-ha-dns"]);
  });

  it.each([
    { name: "a different SSH target", host: "root@other.example", error: /connection override/ },
    { name: "an IP-based API target", server: "http://192.0.2.10:8123", error: /connection override/ },
    { name: "another site's identity", badKey: true, error: /identity override/ },
    { name: "a missing dedicated identity", keyExists: false, error: /dedicated HA key missing/ },
    { name: "uncommissioned Lehigh", site: "lehigh" as Site, commissioned: false, error: /uncommissioned/ },
    { name: "an ambient Newark token at Lehigh", site: "lehigh" as Site, error: /Ambient HASS_TOKEN/ },
  ])("rejects $name before every client transport entry point", async testCase => {
    if (testCase.badKey) fs.writeFileSync(path.join(root, "other-site-key"), "different synthetic key marker\n");
    const f = fixture({
      site: testCase.site,
      commissioned: testCase.commissioned,
      keyExists: testCase.keyExists,
      env: {
        HASS_TOKEN: "synthetic-ambient-token",
        ...(testCase.badKey ? { HASS_SSH_IDENTITY: path.join(root, "other-site-key") } : {}),
      },
    });
    const options = { host: testCase.host ?? f.options.host, server: testCase.server ?? f.options.server };
    const operations = [
      () => f.client.getAccessToken(options),
      () => f.client.fetchStates(options, "synthetic-explicit-token"),
      () => f.client.fetchState(options, "synthetic-explicit-token", "switch.synthetic"),
      () => f.client.callService(options, "synthetic-explicit-token", "switch", "turn_on", {}),
      () => f.client.callHomeAssistantWs(options, "synthetic-explicit-token", { type: "config/entity_registry/list" }),
      () => f.cli.main(["inventory", "--host", options.host, "--server", options.server]),
    ];
    // runSsh has only a host argument, so an API-only override does not apply.
    if (!testCase.server) operations.push(() => f.client.runSsh(options.host, "cat /config/.storage/auth"));
    for (const operation of operations) {
      await expect(Promise.resolve().then(operation)).rejects.toThrow(testCase.error);
    }
    expect(f.calls.map(call => [call.command, call.args[1]])).toEqual([["bash", "show"]]);
    expect(f.sockets).toEqual([]);
    expect(fs.existsSync(f.ctx.inventory_root)).toBe(false);
  });

  it.each((["newark", "lehigh"] as const).flatMap(site => [
    ["state", "switch.synthetic"],
    ["call", "switch.turn_on", "--entity-id", "switch.synthetic"],
    ["inventory"],
  ].map(argv => ({ site, command: argv[0], argv }))))(
    "stops $site $command after SSH authentication failure without token or network fallback", async ({ site, argv }) => {
    const f = fixture({ site, sshFailure: true });
    await expect(f.cli.main(argv)).rejects.toThrow("ssh failed (exit 255): Permission denied (publickey).");
    expect(f.calls.map(call => call.command)).toEqual(["bash", "bash", "ssh"]);
    expect(f.sockets).toEqual([]);
    expect(fs.existsSync(f.ctx.inventory_root)).toBe(false);
  });
});
