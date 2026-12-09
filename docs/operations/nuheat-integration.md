# Nuheat integration recovery

The archived Nuheat proposal grouped bathroom sauna and floor heating behind
one-tap Heat and setback actions. The current dashboard tests expect the
Bathroom room to have no mapped thermostat. Establish current equipment and
owner-approved operating limits before adding either action.

## Establish the current controls

1. Identify each physical controller and the equipment it governs. Match each
   controller to its Home Assistant entity through a read-only inventory and
   physical observation. Record the actual integration, available HVAC modes,
   measured-temperature source, and behavior when the connection is lost.
2. Verify the temperature unit, allowed setpoint range, equipment and flooring
   limits, and maximum heating duration for each device. Obtain separate owner
   approval for each target and setback value. The archived proposal left the
   units and operating duration unspecified.
3. Define the behavior for unavailable equipment, delayed responses, and
   partial success. Agree on a manual stop and any automatic return to setback
   before enabling heat requests.

## Validate the Home Assistant actions

Keep entity selection and per-device limits in Home Assistant. The Grid
Dashboard can call named actions and show their observed result. Use the
supported site configuration path and keep live registry captures and
credentials in private evidence. [Home Assistant configuration](../../new-hass-configs/README.md) · [Dashboard upgrade plan](../plan-dashboard-upgrade.md)

Start with tests for the entity allowlist, setpoint bounds, and failure
handling. Once the plan is approved, verify one device at a time with a
person present. Record the command acknowledgement, physical response,
authoritative state, and manual rollback before evaluating a combined action.
