import { describe, expect, it } from "vitest";
import { allocatedHomeKitAid, applyHomeKitOptions, checkHomeKitThermostatStage, desiredHomeKitExport,
  explicitHomeKitFilter, homeKitControls, inspectHomeKitThermostats, loadHomeKitCatalog, parseHomeKitArguments } from "./homekit";
import { loadPlacements } from "./area-placement";

describe("HomeKit exposure contract", () => {
  it("exports reviewed fixtures and only public scene wrappers", () => {
    const controls = homeKitControls();
    expect(controls.fixtures).toHaveLength(38);
    expect(controls.presets).toHaveLength(36);
    expect(controls.thermostats).toEqual([
      { entityId: "climate.kitchen", name: "Thermostat", areaId: "kitchen" },
      { entityId: "climate.bedroom", name: "Thermostat", areaId: "bedroom" },
      { entityId: "climate.office", name: "Thermostat", areaId: "office" },
    ]);
    expect(controls.includeEntities).toHaveLength(77);
    expect(controls.includeEntities).not.toContain("climate.living_room");
    expect(controls.presets.every(p => p.entityId.startsWith("script.fast_scene_"))).toBe(true);
    expect(controls.includeEntities).not.toContain("script.fast_scene_dispatch");
    expect(controls.includeEntities).not.toContain("scene.office_high");
    expect(controls.includeEntities).not.toContain("script.fast_scene_closet_medium");
    expect(controls.includeEntities).not.toContain("script.fast_scene_closet_low");
    expect(controls.presets.filter(p => p.areaId === "closet").map(p => p.name)).toEqual(["Closet On", "Closet Off"]);
    expect(controls.presets.find(p => p.entityId === "script.fast_scene_outdoor_high")?.name).toBe("Patio Bright");
    expect(controls.presets.every(p => p.triggerName === `Apply ${p.name}`)).toBe(true);
  });
  it("derives physical and preset rooms from reviewed placements without guessing from scene scope or IDs", () => {
    const controls = homeKitControls();
    expect(controls.fixtures.find(f => f.entityId === "light.light_dining_nook")?.areaId).toBe("dining_room");
    expect(controls.presets.find(p => p.entityId === "script.fast_scene_makerroom_high")).toMatchObject({ areaId: "maker_room", name: "Maker Room Bright" });
    expect(controls.presets.find(p => p.entityId === "script.fast_scene_outdoor_low")).toMatchObject({ areaId: "outdoor", name: "Patio Dim" });
    expect(controls.presets.find(p => p.entityId === "script.fast_scene_guest_bathroom_low")).toMatchObject({ areaId: "guest_bathroom", name: "Guest Bathroom Dim" });
    expect(controls.presets.find(p => p.entityId === "script.fast_scene_all_off")).toMatchObject({ areaId: null, name: "House Lights Out" });

    const placements = loadPlacements();
    placements.entities.find(p => p.entityId === "script.fast_scene_office_high")!.areaId = "dining_room";
    expect(homeKitControls(loadHomeKitCatalog(), placements).presets.find(p => p.entityId === "script.fast_scene_office_high"))
      .toMatchObject({ areaId: "dining_room", name: "Dining Room Bright" });
  });
  it("refuses missing or unconfirmed placements rather than falling back to a name or a default room", () => {
    const placements = loadPlacements();
    placements.entities = placements.entities.filter(p => p.entityId !== "script.fast_scene_outdoor_low");
    expect(() => homeKitControls(loadHomeKitCatalog(), placements)).toThrow(/preset needs a reviewed placement/);

    const fixtures = loadPlacements();
    const fixture = fixtures.devices.find(p => p.entityId === "light.light_dining_nook")!;
    fixture.areaId = null;
    fixture.status = "unconfirmed";
    expect(() => homeKitControls(loadHomeKitCatalog(), fixtures)).toThrow(/fixture needs an assigned placement/);
  });
  it("requires explicit names for special presets and rejects the old duplicated catalog schema", () => {
    const catalog = loadHomeKitCatalog();
    delete catalog.presetNames.all_off;
    expect(() => homeKitControls(catalog)).toThrow(/Missing HomeKit preset name/);
    catalog.schema = 2;
    expect(() => homeKitControls(catalog)).toThrow(/Unsupported HomeKit catalog schema/);
  });
  it("keeps future discoveries private by using no domain includes", () => {
    expect(explicitHomeKitFilter(["light.test"])).toEqual({ include_domains: [], include_entities: ["light.test"], exclude_domains: [], exclude_entities: [] });
  });
  it("verifies retained accessory IDs using platform/domain/unique ID, including migration fallbacks", () => {
    const entity = { entity_id: "light.fixture", platform: "fixture", unique_id: "current", previous_unique_id: "previous" };
    expect(allocatedHomeKitAid(entity, { "fixture.light.current": 42, "light.fixture": 9 })).toBe(42);
    expect(allocatedHomeKitAid(entity, { "fixture.light.previous": 41 })).toBe(41);
    expect(allocatedHomeKitAid(entity, { "light.fixture": 9 })).toBe(9);
    expect(allocatedHomeKitAid(entity, {})).toBeUndefined();
  });
  it.each(["light.light_kitchen_upper_white", "light.hue_room_office", "light.fancontroller_1_neopixel_light", "light.light_guestbathroom_overhead", "switch.light_bedroom_flamingopower"])("rejects diagnostic, overlapping, or protected export %s", entityId => {
    const catalog = loadHomeKitCatalog();
    catalog.fixtures.push({ entityId, name: "Unsafe" });
    expect(() => homeKitControls(catalog)).toThrow(/Excluded/);
  });
  it("rejects duplicate IDs, room-qualified names, and internal scripts", () => {
    const catalog = loadHomeKitCatalog();
    catalog.fixtures.push(catalog.fixtures[0]);
    expect(() => homeKitControls(catalog)).toThrow(/Duplicate/);
    const names = loadHomeKitCatalog();
    names.fixtures[1].name = names.fixtures[0].name;
    expect(() => homeKitControls(names)).toThrow(/Ambiguous/);
    const internal = loadHomeKitCatalog();
    internal.presetSceneIds.push("dispatch");
    expect(() => homeKitControls(internal)).toThrow(/not a scene wrapper/);
    const presets = loadHomeKitCatalog();
    presets.presetSceneIds.push(presets.presetSceneIds[0]);
    expect(() => homeKitControls(presets)).toThrow(/Duplicate/);
  });
});

describe("HomeKit thermostat rollout", () => {
  const controls = homeKitControls();
  const stage = (...args: string[]) => desiredHomeKitExport(controls, parseHomeKitArguments(args));
  const oldExports = stage("--thermostats=none").desired;
  const kitchenId = "climate.kitchen";
  const kitchenExports = stage("--thermostats=kitchen").desired;
  const finalExports = stage("--thermostats=all").desired;

  it("keeps all 74 fixtures and preset exports through each explicit stage and the permanent target", () => {
    expect(oldExports).toHaveLength(74);
    expect(kitchenExports).toEqual([...oldExports, kitchenId].sort());
    expect(finalExports).toEqual([...oldExports, kitchenId, "climate.bedroom", "climate.office"].sort());
    expect(stage().desired).toEqual(finalExports);
    expect(stage("--fixtures-only").desired).toEqual(controls.fixtures.map(f => f.entityId).sort());
    expect(explicitHomeKitFilter(finalExports).include_domains).toEqual([]);
    expect(() => stage("--thermostats=kitchen", "--fixtures-only")).toThrow(/Usage/);
    expect(() => stage("--thermostats=kitchen", "--thermostats=none")).toThrow(/Usage/);
    expect(() => stage("--thermostats=living_room")).toThrow(/Usage/);
  });

  it("requires the full base and permits only explicit in-scope climate exports during staging", () => {
    const permitted = controls.thermostats.map(t => t.entityId);
    expect(() => checkHomeKitThermostatStage({ filter: explicitHomeKitFilter(oldExports) }, oldExports, permitted)).not.toThrow();
    expect(() => checkHomeKitThermostatStage({ filter: explicitHomeKitFilter(kitchenExports) }, oldExports, permitted)).not.toThrow();
    for (const filter of [
      explicitHomeKitFilter(oldExports.slice(1)),
      explicitHomeKitFilter([...oldExports, "climate.living_room"]),
      explicitHomeKitFilter([...kitchenExports, kitchenId]),
      { ...explicitHomeKitFilter(oldExports), unexpected_filter: ["climate"] },
      { ...explicitHomeKitFilter(oldExports), include_domains: ["climate"] },
      { ...explicitHomeKitFilter(oldExports), exclude_entities: ["climate.living_room"] },
    ]) {
      expect(() => checkHomeKitThermostatStage({ filter }, oldExports, permitted)).toThrow(/review bridge drift/);
    }
  });

  it("reports add, remove and wrong-type drift, and is idempotent once saved", () => {
    const filter = explicitHomeKitFilter(kitchenExports);
    const typed = { [kitchenId]: { type: "thermostat" } };
    expect(inspectHomeKitThermostats({ filter, entity_config: typed }, [kitchenId]).changeRequired).toBe(false);
    expect(inspectHomeKitThermostats({ filter, entity_config: typed }, []).changeRequired).toBe(true);
    expect(inspectHomeKitThermostats({ filter: explicitHomeKitFilter(oldExports) }, [kitchenId]).changeRequired).toBe(true);
    expect(inspectHomeKitThermostats({ filter: explicitHomeKitFilter(oldExports), entity_config: typed }, []).changeRequired).toBe(false);
    expect(inspectHomeKitThermostats({ filter }, [kitchenId]).types).toEqual(
      [{ entityId: kitchenId, selected: true, savedType: null }]);
    expect(inspectHomeKitThermostats({ filter, entity_config: { [kitchenId]: { type: "heater_cooler" } } }, [kitchenId]).changeRequired).toBe(true);
  });

  it("validates thermostat placement, exclusions, and room-qualified names against the other controls", () => {
    const hold = loadHomeKitCatalog();
    hold.thermostats.push({ entityId: "climate.living_room", name: "Thermostat" });
    expect(() => homeKitControls(hold)).toThrow(/Excluded/);
    const placements = loadPlacements();
    placements.devices = placements.devices.filter(p => p.entityId !== kitchenId);
    expect(() => homeKitControls(loadHomeKitCatalog(), placements)).toThrow(/assigned Nest placement/);
    const names = loadHomeKitCatalog();
    names.thermostats[0].name = names.fixtures.find(f => f.entityId === "light.light_kitchen_upper")!.name;
    expect(() => homeKitControls(names)).toThrow(/Ambiguous HomeKit name/);
    const unnamed = loadHomeKitCatalog();
    unnamed.thermostats[0].name = " ";
    expect(() => homeKitControls(unnamed)).toThrow(/Missing HomeKit name/);
  });
});

describe("Home Assistant HomeKit options forms", () => {
  const form = (step_id: string) => ({ type: "form", flow_id: "SYNTHETIC_FLOW", step_id });
  const choice = (name: string, options = ["automatic", "thermostat", "heater_cooler"]) => ({
    name, selector: { select: { options, multiple: false } },
  });
  const kitchen = "climate.kitchen";
  const bedroom = "climate.bedroom";
  const light = "light.fixture";
  const entry = "SYNTHETIC_BRIDGE";
  const devices = ["synthetic-trigger"];
  const completed = { type: "create_entry" };
  const replay = (steps: Array<Awaited<ReturnType<Parameters<typeof applyHomeKitOptions>[0]>>>) => {
    const calls: [string, Record<string, unknown>][] = [];
    const post = async (resource: string, body: Record<string, unknown>) => {
      calls.push([resource, body]);
      const step = steps.shift();
      if (!step) throw new Error("Unexpected options request");
      return step;
    };
    return { calls, post };
  };

  it("keeps the existing no-climate flow and retains device triggers without sending domain-wide selections", async () => {
    const { post, calls } = replay([form("init"), form("include"), form("bridged_device_triggers"), completed]);
    await applyHomeKitOptions(post, entry, [light], devices);
    expect(calls).toEqual([
      ["", { handler: entry }],
      ["/SYNTHETIC_FLOW", { mode: "bridge", include_exclude_mode: "include", domains: ["light"] }],
      ["/SYNTHETIC_FLOW", { entities: [light] }],
      ["/SYNTHETIC_FLOW", { devices }],
    ]);
  });

  it("submits Thermostat by the exact HA field labels in a differently sorted climate form", async () => {
    const label = "Upstairs (climate.bedroom) [Heater Cooler]";
    const climate = { ...form("climate"), data_schema: [choice(label), choice(kitchen)] };
    const { post, calls } = replay([form("init"), form("include"), climate, form("bridged_device_triggers"), completed]);
    await applyHomeKitOptions(post, entry, [kitchen, bedroom, light], devices);
    expect(calls[2][1]).toEqual({ entities: [kitchen, bedroom, light] });
    expect(calls[3][1]).toEqual({ [label]: "thermostat", [kitchen]: "thermostat" });
    expect(calls[4][1]).toEqual({ devices });
  });

  it.each([
    ["absent", form("bridged_device_triggers"), /Expected HomeKit options form: climate/],
    ["missing field", { ...form("climate"), data_schema: [choice(kitchen)] }, /exactly the selected/],
    ["ambiguity", { ...form("climate"), data_schema: [choice(kitchen), choice("Duplicate (climate.kitchen)")] }, /ambiguous/],
    ["extra room", { ...form("climate"), data_schema: [choice(kitchen), choice("climate.living_room")] }, /ambiguous/],
    ["wrong choices", { ...form("climate"), data_schema: [choice(kitchen), choice(bedroom, ["automatic"])] }, /Thermostat choice missing/],
  ])("stops before committing when the climate form is %s", async (_case, climate, error) => {
    const { post, calls } = replay([form("init"), form("include"), climate]);
    await expect(applyHomeKitOptions(post, entry, [kitchen, bedroom, light], devices)).rejects.toThrow(error);
    expect(calls).toHaveLength(3);
  });

  it("stops before writing through an unexpected flow identifier", async () => {
    const { post, calls } = replay([form("init"), { ...form("include"), flow_id: "DIFFERENT_FLOW" }]);
    await expect(applyHomeKitOptions(post, entry, [light], devices)).rejects.toThrow(/flow ID changed/);
    expect(calls).toHaveLength(2);
  });

  it("stops before committing if an unexpected climate form appears on lighting-only rollback", async () => {
    const { post, calls } = replay([form("init"), form("include"), form("climate")]);
    await expect(applyHomeKitOptions(post, entry, [light], devices)).rejects.toThrow(/Expected HomeKit options form: bridged_device_triggers/);
    expect(calls).toHaveLength(3);
  });
});
