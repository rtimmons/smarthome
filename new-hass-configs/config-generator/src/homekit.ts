import * as fs from "node:fs";
import * as path from "node:path";
import { devices } from "./devices";
import { scenes } from "./scenes";
import { homeModelRoot, loadPlacements, loadRooms, validatePlacements } from "./area-placement";
import { getFastSceneScriptEntityId } from "./scene-generation";
import { getScenePresetLevel, SCENE_PRESET_LABELS } from "./scene-presets";

export interface HomeKitFixture {
  entityId: string;
  name: string;
  displayAs?: "light";
}
export interface HomeKitControl extends HomeKitFixture {
  areaId: string | null;
}
export interface HomeKitThermostat {
  entityId: string;
  name: string;
}
export interface HomeKitCatalog {
  schema: number;
  bridge: { name: string; port: number };
  fixtures: HomeKitFixture[];
  thermostats: HomeKitThermostat[];
  presetSceneIds: string[];
  presetNames: Record<string, string>;
  excludedEntities: { entityId: string; reason: string }[];
  excludedPatterns: { pattern: string; reason: string }[];
}
export const loadHomeKitCatalog = (): HomeKitCatalog => JSON.parse(
  fs.readFileSync(path.join(homeModelRoot, "homekit-catalog.json"), "utf8")
);
export function homeKitControls(catalog = loadHomeKitCatalog(), placements = loadPlacements()) {
  if (catalog.schema !== 3) throw new Error("Unsupported HomeKit catalog schema");
  const areas = new Map(loadRooms().areas.map(a => [a.id, a.name]));
  validatePlacements(placements, [...areas.keys()]);
  const physical = new Map([...placements.devices, ...placements.entities]
    .flatMap(p => [p.entityId, ...(p.relatedEntityIds ?? [])].map(id => [id, p] as const)));
  const seenIds = new Set<string>();
  for (const entityId of [...catalog.fixtures.map(f => f.entityId), ...catalog.thermostats.map(t => t.entityId), ...catalog.presetSceneIds.map(getFastSceneScriptEntityId)]) {
    if (seenIds.has(entityId)) throw new Error(`Duplicate HomeKit entity: ${entityId}`);
    seenIds.add(entityId);
    const excluded = catalog.excludedEntities.some(e => e.entityId === entityId)
      || catalog.excludedPatterns.some(e => new RegExp(e.pattern).test(entityId));
    if (excluded) throw new Error(`Excluded HomeKit entity: ${entityId}`);
  }
  for (const sceneId of Object.keys(catalog.presetNames)) {
    if (!catalog.presetSceneIds.includes(sceneId)) throw new Error(`Unused HomeKit preset name: ${sceneId}`);
  }
  const logical = [...Object.values(devices.lights), ...Object.values(devices.outlets)];
  const fixtures: HomeKitControl[] = catalog.fixtures.map(fixture => {
    const placement = physical.get(fixture.entityId);
    if (!placement || placement.status !== "assigned" || placement.areaId === null) {
      throw new Error(`HomeKit fixture needs an assigned placement: ${fixture.entityId}`);
    }
    const device = logical.find(d => d.entity === fixture.entityId);
    if (device?.sceneStatus === "temporarily_excluded" || device?.inventoryStatus === "temporarily_removed"
      || device?.allowSceneTurnOff === false) throw new Error(`Protected HomeKit fixture: ${fixture.entityId}`);
    if (!/^(light|switch)\./.test(fixture.entityId)) throw new Error(`Unsupported fixture: ${fixture.entityId}`);
    return { ...fixture, areaId: placement.areaId };
  });
  const thermostats = catalog.thermostats.map(thermostat => {
    const placement = physical.get(thermostat.entityId);
    if (!thermostat.entityId.startsWith("climate.") || placement?.platform !== "nest"
        || placement.status !== "assigned" || placement.areaId === null) {
      throw new Error("HomeKit thermostat needs an assigned Nest placement: " + thermostat.entityId);
    }
    return { ...thermostat, areaId: placement.areaId };
  });
  const presets: HomeKitControl[] = catalog.presetSceneIds.map(sceneId => {
    const entityId = getFastSceneScriptEntityId(sceneId);
    if (!Object.prototype.hasOwnProperty.call(scenes, sceneId)) throw new Error(`Preset is not a scene wrapper: ${entityId}`);
    const placement = physical.get(entityId);
    if (!placement || placement.platform !== "script" || !["assigned", "whole_home"].includes(placement.status)) {
      throw new Error(`HomeKit preset needs a reviewed placement: ${entityId}`);
    }
    const level = getScenePresetLevel(sceneId);
    const name = catalog.presetNames[sceneId]
      ?? (level && placement.areaId !== null ? `${areas.get(placement.areaId)} ${SCENE_PRESET_LABELS[level]}` : undefined);
    if (name === undefined) throw new Error(`Missing HomeKit preset name: ${sceneId}`);
    return { entityId, areaId: placement.areaId, name };
  });
  const spokenNames = new Set<string>();
  for (const control of [...fixtures, ...thermostats, ...presets]) {
    if (!control.name.trim()) throw new Error(`Missing HomeKit name: ${control.entityId}`);
    const spoken = (control.entityId.startsWith("script.") ? control.name : `${areas.get(control.areaId!)} ${control.name}`).toLowerCase();
    if (spokenNames.has(spoken)) throw new Error(`Ambiguous HomeKit name: ${spoken}`);
    spokenNames.add(spoken);
  }
  const includeEntities = [...seenIds].sort();
  if (includeEntities.length > 149) throw new Error("HomeKit catalog exceeds one bridge's accessory capacity");
  return { fixtures, thermostats,
    presets: presets.map(preset => ({ ...preset, triggerName: `Apply ${preset.name}` })),
    includeEntities };
}

interface HomeKitFilter {
  include_domains: string[];
  include_entities: string[];
  exclude_domains: string[];
  exclude_entities: string[];
}

export function explicitHomeKitFilter(includeEntities: string[]): HomeKitFilter {
  return { include_domains: [], include_entities: [...includeEntities].sort(), exclude_domains: [], exclude_entities: [] };
}

export const HOMEKIT_THERMOSTAT_TYPE = "thermostat";

export function parseHomeKitArguments(args: string[]) {
  const stages = args.filter(a => a.startsWith("--thermostats="));
  const stage = stages[0]?.slice("--thermostats=".length);
  const fixturesOnly = args.includes("--fixtures-only");
  if (args.some(a => !["--apply", "--fixtures-only"].includes(a) && !a.startsWith("--thermostats="))
      || stages.length > 1 || (stage !== undefined && !["none", "kitchen", "all"].includes(stage))
      || (stage !== undefined && fixturesOnly)) {
    throw new Error("Usage: homekit-audit/homekit-apply [--fixtures-only | --thermostats=none|kitchen|all]");
  }
  return { apply: args.includes("--apply"), fixturesOnly, stage };
}

export function desiredHomeKitExport(controls: ReturnType<typeof homeKitControls>, args: ReturnType<typeof parseHomeKitArguments>) {
  const thermostats = args.fixturesOnly || args.stage === "none" ? [] : controls.thermostats.filter(
    t => args.stage !== "kitchen" || t.entityId === "climate.kitchen");
  if (args.stage === "kitchen" && thermostats.length !== 1) throw new Error("Kitchen thermostat is missing from the HomeKit catalog");
  const presets = args.fixturesOnly ? [] : controls.presets;
  const base = [...controls.fixtures, ...presets].map(control => control.entityId);
  const thermostatIds = thermostats.map(t => t.entityId);
  return { thermostats, presets, base, thermostatIds, desired: [...base, ...thermostatIds].sort() };
}

interface HomeKitBridgeOptions {
  filter: HomeKitFilter;
  entity_config?: Record<string, { type?: string }>;
}

export function inspectHomeKitThermostats(options: HomeKitBridgeOptions, thermostatIds: string[]) {
  const current = options.filter.include_entities.filter(id => id.startsWith("climate."));
  const domainIncluded = options.filter.include_domains.includes("climate");
  const types = thermostatIds.map(entityId => ({ entityId, selected: current.includes(entityId),
    savedType: options.entity_config?.[entityId]?.type ?? null }));
  return { current, domainIncluded, types,
    changeRequired: domainIncluded || current.some(id => !thermostatIds.includes(id))
      || types.some(t => !t.selected || t.savedType !== HOMEKIT_THERMOSTAT_TYPE) };
}

export function checkHomeKitThermostatStage(options: HomeKitBridgeOptions, base: string[], allowedThermostats: string[]) {
  const { filter } = options;
  const otherEntities = filter.include_entities.filter(id => !id.startsWith("climate."));
  if (Object.keys(filter).length !== 4 || filter.include_domains.length
      || filter.exclude_domains.length || filter.exclude_entities.length
      || new Set(filter.include_entities).size !== filter.include_entities.length
      || otherEntities.length !== base.length
      || base.some(id => !otherEntities.includes(id))
      || filter.include_entities.some(id => id.startsWith("climate.") && !allowedThermostats.includes(id))) {
    throw new Error("Thermostat stage requires the existing explicit fixture and preset allowlist; review bridge drift separately");
  }
}

interface HomeKitOptionsResult {
  type: string;
  step_id?: string;
  flow_id?: string;
  data_schema?: { name: string; selector?: { select?: { options: string[]; multiple?: boolean } } }[];
}

function climateFormSelections(form: HomeKitOptionsResult, thermostatIds: string[]) {
  const selections = new Map<string, string>();
  if (!Array.isArray(form.data_schema) || form.data_schema.length !== thermostatIds.length) {
    throw new Error("HomeKit climate form does not have exactly the selected thermostat fields");
  }
  for (const field of form.data_schema) {
    // Core 2026.12.1 sends the exact form key, including an optional current accessory suffix.
    const match = typeof field?.name === "string" && field.name.match(
      /^(?:.* \((climate\.[a-z0-9_]+)\)|(climate\.[a-z0-9_]+))(?: \[(?:Thermostat|Heater Cooler)\])?$/s);
    const entityId = match && (match[1] ?? match[2]);
    const selector = field?.selector?.select;
    if (!entityId || !thermostatIds.includes(entityId) || selections.has(entityId)
        || selector?.multiple === true || !Array.isArray(selector?.options)
        || !selector.options.includes(HOMEKIT_THERMOSTAT_TYPE)) {
      throw new Error("Unknown or ambiguous HomeKit climate field, or Thermostat choice missing");
    }
    selections.set(entityId, field.name);
  }
  return Object.fromEntries([...selections.values()].map(label => [label, HOMEKIT_THERMOSTAT_TYPE]));
}

export async function applyHomeKitOptions(
  post: (resource: string, body: Record<string, unknown>) => Promise<HomeKitOptionsResult>,
  entryId: string, desired: string[], devices: string[],
) {
  const thermostatIds = desired.filter(id => id.startsWith("climate."));
  let flowId: string | undefined;
  const expectForm = (result: HomeKitOptionsResult, step: string) => {
    if (result.type !== "form" || result.step_id !== step || typeof result.flow_id !== "string" || !result.flow_id) {
      throw new Error("Expected HomeKit options form: " + step);
    }
    if (flowId !== undefined && result.flow_id !== flowId) throw new Error("HomeKit options flow ID changed");
    flowId = result.flow_id;
    return "/" + encodeURIComponent(flowId);
  };
  let flow = await post("", { handler: entryId });
  flow = await post(expectForm(flow, "init"), { mode: "bridge", include_exclude_mode: "include",
    domains: [...new Set(desired.map(id => id.split(".")[0]))] });
  flow = await post(expectForm(flow, "include"), { entities: desired });
  if (thermostatIds.length) {
    flow = await post(expectForm(flow, "climate"), climateFormSelections(flow, thermostatIds));
  }
  flow = await post(expectForm(flow, "bridged_device_triggers"), { devices });
  if (flow.type !== "create_entry") throw new Error("HomeKit options flow did not finish");
}

/** Match HA's stable AID keys; raw entity IDs are only the fallback. */
export function allocatedHomeKitAid(entity: { entity_id: string; platform: string; unique_id: string; previous_unique_id?: string | null }, allocations: Record<string, number>) {
  const prefix = `${entity.platform}.${entity.entity_id.split(".")[0]}.`;
  const keys = [`${prefix}${entity.unique_id}`,
    ...(entity.previous_unique_id ? [`${prefix}${entity.previous_unique_id}`] : []), entity.entity_id];
  return keys.map(key => allocations[key]).find(aid => aid !== undefined);
}
