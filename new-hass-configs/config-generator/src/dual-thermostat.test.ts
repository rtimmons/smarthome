import { describe, expect, it } from "vitest";

import { ADJUST_BOTH_ROOMS_SCRIPT_ID, generateAdjustBothRoomsScript } from "./dual-thermostat";
import { generateScripts } from "./generate";
import { generateFastScriptsFromRegistry } from "./scene-generation";
import { scenes } from "./scenes";

describe("Adjust Both Rooms generator", () => {
  it("adds the direct script without changing the fast scene registry", () => {
    const { [ADJUST_BOTH_ROOMS_SCRIPT_ID]: script, ...fastScripts } = generateScripts();
    expect(ADJUST_BOTH_ROOMS_SCRIPT_ID).toBe("adjust_both_rooms");
    expect(script).toEqual(generateAdjustBothRoomsScript());
    expect(fastScripts).toEqual(generateFastScriptsFromRegistry(scenes));
  });

  it("validates both whole Fahrenheit fields and both thermostats before dispatch", () => {
    const script = generateAdjustBothRoomsScript();
    expect(script.mode).toBe("single");
    expect(Object.keys(script.fields ?? {})).toEqual(["kitchen_f", "bedroom_f"]);

    const [inputCheck, preflight, preflightCheck, dispatch] = script.sequence;
    expect(inputCheck.if).toContain("kitchen_f is not defined");
    expect(inputCheck.if).toContain("bedroom_f is not defined");
    for (const [room, field] of [["kitchen", "kitchen_f"], ["bedroom", "bedroom_f"]]) {
      expect(script.fields?.[field]).toMatchObject({
        required: true,
        selector: { number: { step: 1, unit_of_measurement: "°F" } },
      });
      expect(inputCheck.if).toContain(`${field} is not boolean`);
      expect(inputCheck.if).toContain(`${field} != (${field} | int)`);
      const readiness = preflight.variables[`${room}_preflight`];
      expect(readiness).toContain(`is_state('climate.${room}', 'heat')`);
      expect(readiness).toContain(`state_attr('climate.${room}', 'preset_mode') in (none, 'none')`);
      expect(readiness).toContain(`state_attr('climate.${room}', 'temperature_unit') == '°F'`);
      expect(readiness).toContain(`state_attr('climate.${room}', 'min_temp')`);
      expect(readiness).toContain(`state_attr('climate.${room}', 'max_temp')`);
      expect(readiness).toContain(`lower <= ${field} <= upper`);
    }
    for (const check of [inputCheck, preflightCheck]) {
      expect(check.then[1]).toHaveProperty("response_variable", "result");
    }
    expect(preflightCheck.if).toContain("kitchen_preflight != 'ready' or bedroom_preflight != 'ready'");
    expect(dispatch.parallel).toHaveLength(2);
  });

  it("uses exactly the two setpoint-only actions and skips matching targets", () => {
    const dispatch = generateAdjustBothRoomsScript().sequence[3];
    const [kitchen, bedroom] = dispatch.parallel.map(
      (branch: { sequence: unknown[] }) => branch.sequence[0]
    );
    expect(kitchen).toMatchObject({
      if: expect.stringContaining("current != kitchen_f"),
      then: [
        {
          action: "climate.set_temperature",
          target: { entity_id: "climate.kitchen" },
          data: { temperature: "{{ kitchen_f }}" },
          continue_on_error: true,
        },
      ],
    });
    expect(bedroom).toMatchObject({
      if: expect.stringContaining("current != bedroom_f"),
      then: [
        {
          action: "climate.set_temperature",
          target: { entity_id: "climate.bedroom" },
          data: { temperature: "{{ bedroom_f }}" },
          continue_on_error: true,
        },
      ],
    });
    expect(kitchen.then).toEqual([
      {
        action: "climate.set_temperature",
        target: { entity_id: "climate.kitchen" },
        data: { temperature: "{{ kitchen_f }}" },
        continue_on_error: true,
      },
    ]);
    expect(bedroom.then[0].data).toEqual({ temperature: "{{ bedroom_f }}" });
  });

  it("waits for both readbacks and returns each observed setpoint even on timeout", () => {
    const [wait, readback, result, stop] = generateAdjustBothRoomsScript().sequence.slice(4);
    expect(wait).toMatchObject({ timeout: { seconds: 5 }, continue_on_timeout: true });
    expect(wait.wait_template).toContain("state_attr('climate.kitchen', 'temperature') == kitchen_f");
    expect(wait.wait_template).toContain("state_attr('climate.bedroom', 'temperature') == bedroom_f");
    expect(Object.keys(readback.variables)).toEqual(["kitchen_observed", "bedroom_observed"]);
    expect(result.variables.result).toContain("kitchen_observed == kitchen_f");
    expect(result.variables.result).toContain("bedroom_observed == bedroom_f");
    expect(result.variables.result).toContain("'partial' if kitchen_ok or bedroom_ok else 'failed'");
    expect(stop).toHaveProperty("response_variable", "result");
  });
});
