#!/usr/bin/env node
/**
 * Home Assistant Configuration Generator
 *
 * This script generates Home Assistant YAML configuration files from TypeScript definitions.
 * It converts type-safe TypeScript objects into the YAML format Home Assistant expects.
 */

import * as fs from "fs";
import * as path from "path";
import * as yaml from "yaml";

import { devices, getDevice } from "./devices";
import { scenes } from "./scenes";
import { automations } from "./automations";
import { getEffectiveAutomationMode } from "./automation-generation";
import { ADJUST_BOTH_ROOMS_SCRIPT_ID, generateAdjustBothRoomsScript } from "./dual-thermostat";
import {
  Automation,
  AutomationRegistry,
  Trigger,
  Action,
  Condition,
  ZWaveJsSceneTrigger,
} from "./types";
import {
  HAScene,
  generateFastScriptsFromRegistry,
  generateFastSceneIntentHelpersFromRegistry,
  generateScenesFromRegistry,
  getFastSceneScriptEntityId,
} from "./scene-generation";

// ============================================================================
// Configuration
// ============================================================================

const OUTPUT_DIR = path.join(__dirname, "../../generated");
const SCENES_OUTPUT = path.join(OUTPUT_DIR, "scenes.yaml");
const AUTOMATIONS_OUTPUT = path.join(OUTPUT_DIR, "automations.yaml");
const SCRIPTS_OUTPUT = path.join(OUTPUT_DIR, "scripts.yaml");
const INPUT_TEXT_OUTPUT = path.join(OUTPUT_DIR, "input_text.yaml");

// ============================================================================
// Automation Generation
// ============================================================================

interface HATrigger {
  trigger: string;
  [key: string]: any;
}

export interface HAAction {
  [key: string]: any;
}

interface HACondition {
  condition: string;
  [key: string]: any;
}

export interface HAAutomation {
  id?: string;
  alias: string;
  description?: string;
  triggers: HATrigger[];
  conditions?: HACondition[];
  actions: HAAction[];
  mode?: string;
  max?: number;
}

function convertTrigger(trigger: Trigger): HATrigger {
  switch (trigger.type) {
    case "zwave_js_scene": {
      const zwaveTrigger = trigger as ZWaveJsSceneTrigger;
      const device = getDevice("switches", zwaveTrigger.device);
      const eventData = device.events?.[zwaveTrigger.event];

      if (!eventData) {
        throw new Error(
          `No event data found for ${zwaveTrigger.device}.${zwaveTrigger.event}`
        );
      }

      if (!device.device_id) {
        throw new Error(
          `Device ID not set for ${zwaveTrigger.device}. Please add device_id to the device definition.`
        );
      }

      return {
        trigger: "event",
        event_type: "zwave_js_value_notification",
        event_data: {
          device_id: device.device_id,
          command_class_name: eventData.command_class_name || "Central Scene",
          property_key_name: eventData.property_key_name || "001",
          value: eventData.value || "KeyPressed",
        },
      };
    }

    case "webhook":
      return {
        trigger: "webhook",
        webhook_id: trigger.webhook_id,
      };

    case "time":
      return {
        trigger: "time",
        at: trigger.at,
      };

    case "state":
      return {
        trigger: "state",
        entity_id: trigger.entity_id,
        ...(trigger.to && { to: trigger.to }),
        ...(trigger.from && { from: trigger.from }),
        ...(trigger.for && { for: trigger.for }),
      };

    case "numeric_state":
      return {
        trigger: "numeric_state",
        entity_id: trigger.entity_id,
        ...(trigger.above !== undefined && { above: trigger.above }),
        ...(trigger.below !== undefined && { below: trigger.below }),
        ...(trigger.for && { for: trigger.for }),
      };

    case "template":
      return {
        trigger: "template",
        value_template: trigger.value_template,
      };

    case "event":
      return {
        trigger: "event",
        event_type: trigger.event_type,
        ...(trigger.event_data && { event_data: trigger.event_data }),
      };

    default:
      throw new Error(`Unsupported trigger type: ${(trigger as any).type}`);
  }
}

export function convertAction(action: Action, originEntityId?: string): HAAction {
  switch (action.type) {
    case "scene":
      return {
        // Keep the wrapper call blocking so the source automation represents
        // the complete scene request, including its convergence pass.
        action: getFastSceneScriptEntityId(action.scene),
        ...(originEntityId && { data: { origin_entity_id: originEntityId } }),
      };

    case "service":
      return {
        action: action.service,
        ...(action.target && { target: action.target }),
        ...(action.data && { data: action.data }),
      };

    case "delay":
      return {
        delay: action.duration,
      };

    case "wait_template":
      return {
        wait_template: action.template,
        ...(action.timeout && { timeout: action.timeout }),
      };

    case "choose":
      return {
        choose: action.choices.map((choice) => ({
          conditions: choice.conditions.map(convertCondition),
          sequence: choice.sequence.map((nestedAction) =>
            convertAction(nestedAction, originEntityId)
          ),
        })),
        ...(action.default && {
          default: action.default.map((nestedAction) =>
            convertAction(nestedAction, originEntityId)
          ),
        }),
      };

    case "repeat":
      return {
        repeat: {
          ...(action.count && { count: action.count }),
          ...(action.while && { while: action.while.map(convertCondition) }),
          ...(action.until && { until: action.until.map(convertCondition) }),
          sequence: action.sequence.map((nestedAction) =>
            convertAction(nestedAction, originEntityId)
          ),
        },
      };

    default:
      throw new Error(`Unsupported action type: ${(action as any).type}`);
  }
}

function convertCondition(condition: Condition): HACondition {
  switch (condition.type) {
    case "state":
      return {
        condition: "state",
        entity_id: condition.entity_id,
        state: condition.state,
      };

    case "numeric_state":
      return {
        condition: "numeric_state",
        entity_id: condition.entity_id,
        ...(condition.above !== undefined && { above: condition.above }),
        ...(condition.below !== undefined && { below: condition.below }),
      };

    case "template":
      return {
        condition: "template",
        value_template: condition.value_template,
      };

    case "time":
      return {
        condition: "time",
        ...(condition.after && { after: condition.after }),
        ...(condition.before && { before: condition.before }),
        ...(condition.weekday && { weekday: condition.weekday }),
      };

    case "zone":
      return {
        condition: "zone",
        entity_id: condition.entity_id,
        zone: condition.zone,
      };

    case "and":
      return {
        condition: "and",
        conditions: condition.conditions.map(convertCondition),
      };

    case "or":
      return {
        condition: "or",
        conditions: condition.conditions.map(convertCondition),
      };

    case "not":
      return {
        condition: "not",
        conditions: condition.conditions.map(convertCondition),
      };

    default:
      throw new Error(`Unsupported condition type: ${(condition as any).type}`);
  }
}

export function generateAutomationsFromRegistry(
  automationRegistry: AutomationRegistry
): HAAutomation[] {
  const output: HAAutomation[] = [];

  for (const [id, automation] of Object.entries(automationRegistry)) {
    try {
      const effectiveMode = getEffectiveAutomationMode(automation);
      const sourceTriggers = Array.isArray(automation.trigger)
        ? automation.trigger
        : [automation.trigger];
      const zwaveSourceEntities = sourceTriggers
        .filter((trigger): trigger is ZWaveJsSceneTrigger =>
          trigger.type === "zwave_js_scene"
        )
        .map((trigger) => getDevice("switches", trigger.device).entity);
      const uniqueZwaveSourceEntities = [...new Set(zwaveSourceEntities)];
      const originEntityId =
        sourceTriggers.length === 1 && uniqueZwaveSourceEntities.length === 1
          ? uniqueZwaveSourceEntities[0]
          : undefined;
      const haAutomation: HAAutomation = {
        id,
        alias: automation.alias,
        ...(automation.description && { description: automation.description }),
        triggers: sourceTriggers.map(convertTrigger),
        ...(automation.condition && {
          conditions: (Array.isArray(automation.condition)
            ? automation.condition
            : [automation.condition]
          ).map(convertCondition),
        }),
        actions: (Array.isArray(automation.action)
          ? automation.action
          : [automation.action]
        ).map((action) => convertAction(action, originEntityId)),
        ...(effectiveMode && { mode: effectiveMode }),
        ...(automation.max && { max: automation.max }),
      };

      output.push(haAutomation);
    } catch (error) {
      console.error(`Error generating automation ${id}:`, error);
      throw error;
    }
  }

  return output;
}

// ============================================================================
// Main Generator
// ============================================================================

function generateScenes(): HAScene[] {
  return generateScenesFromRegistry(scenes);
}

export function generateScripts() {
  return {
    ...generateFastScriptsFromRegistry(scenes),
    [ADJUST_BOTH_ROOMS_SCRIPT_ID]: generateAdjustBothRoomsScript(),
  };
}

function main() {
  console.log("Home Assistant Configuration Generator");
  console.log("======================================\n");

  // Ensure output directory exists
  if (!fs.existsSync(OUTPUT_DIR)) {
    fs.mkdirSync(OUTPUT_DIR, { recursive: true });
  }

  // Generate scenes
  console.log("Generating scenes...");
  const haScenes = generateScenes();
  const scenesYaml = yaml.stringify(haScenes);
  fs.writeFileSync(SCENES_OUTPUT, scenesYaml, "utf8");
  console.log(`  ✓ Generated ${haScenes.length} scenes -> ${SCENES_OUTPUT}`);

  // Generate scripts
  console.log("Generating scripts...");
  const haScripts = generateScripts();
  const scriptsYaml = yaml.stringify(haScripts);
  fs.writeFileSync(SCRIPTS_OUTPUT, scriptsYaml, "utf8");
  console.log(
    `  ✓ Generated ${Object.keys(haScripts).length} scripts -> ${SCRIPTS_OUTPUT}`
  );

  console.log("Generating fast-scene intent helpers...");
  const intentHelpers = generateFastSceneIntentHelpersFromRegistry(scenes);
  const inputTextYaml = yaml.stringify(intentHelpers);
  fs.writeFileSync(INPUT_TEXT_OUTPUT, inputTextYaml, "utf8");
  console.log(
    `  ✓ Generated ${Object.keys(intentHelpers).length} intent helpers -> ${INPUT_TEXT_OUTPUT}`
  );

  // Generate automations
  console.log("Generating automations...");
  const haAutomations = generateAutomationsFromRegistry(automations);
  const automationsYaml = yaml.stringify(haAutomations);
  fs.writeFileSync(AUTOMATIONS_OUTPUT, automationsYaml, "utf8");
  console.log(`  ✓ Generated ${haAutomations.length} automations -> ${AUTOMATIONS_OUTPUT}`);

  console.log("\nGeneration complete!");
  console.log("\nNext steps:");
  console.log("  1. Review generated files in generated/");
  console.log("  2. Run 'just check' to validate configuration");
  console.log("  3. Run 'just deploy' to deploy to Home Assistant");
}

// Run generator
if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error("\nError during generation:");
    console.error(error);
    process.exit(1);
  }
}
