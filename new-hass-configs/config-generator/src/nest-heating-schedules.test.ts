import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import * as yaml from "yaml";

const schedules = yaml.parse(
  readFileSync(resolve(process.cwd(), "../packages/nest_heating_schedules.yaml"), "utf8")
).automation;

describe.each(["living_room", "bedroom", "kitchen", "office"])("%s Nest schedule", (room) => {
  const schedule = schedules.find(
    (candidate: { id: string }) => candidate.id === `${room}_heating_schedule`
  );

  it("leaves local edits, restarts, reconnects and re-enabling alone between schedule times", () => {
    expect(schedule.triggers).toEqual([
      { trigger: "time", at: "08:00:00" },
      { trigger: "time", at: "22:00:00" },
    ]);
    // Preserve Home Assistant's restored pause state instead of forcing enablement.
    expect(schedule.initial_state).toBeUndefined();
  });

  it("requires Heat mode and a non-Eco preset before writing this room's target", () => {
    const write = schedule.actions.findIndex(
      (action: { action?: string }) => action.action === "climate.set_temperature"
    );
    expect(write).toBeGreaterThan(0);
    const guards = schedule.actions.slice(0, write);
    expect(guards).toContainEqual({
      condition: "state",
      entity_id: `climate.${room}`,
      state: "heat",
    });
    expect(guards).toContainEqual({
      condition: "template",
      value_template: `{{ state_attr('climate.${room}', 'preset_mode') != 'eco' }}`,
    });
    expect(schedule.actions[write].target).toEqual({ entity_id: `climate.${room}` });
  });
});
