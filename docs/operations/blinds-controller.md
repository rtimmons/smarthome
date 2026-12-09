# Blinds controller recovery

The archived blinds branch separated a Raspberry Pi relay service from the
old Grid Dashboard. The current dashboard has presentation support for blind
actions, and its room-layout tests verify that the shipped layouts omit those
actions. Recover the hardware and Home Assistant action boundary before
enabling any controls. [Dashboard upgrade plan](../plan-dashboard-upgrade.md)

## Historical controller

The old service ran on port 3000 on a dedicated Pi. It opened I²C bus 1 and
pulsed relays by writing a bit to register `0x10`, waiting synchronously, then
writing zero. Up and down used two-second pulses. The two supported midpoint
actions used four-second pulses. The responses reported process-local state
that initialized to `up` on startup.

This is the historical mapping from the archived controller source. Trace the
current board and relay wiring with the motors isolated before relying on it.

| Blind | Up address and bit | Down address and bit | Mid address and bit |
| --- | --- | --- | --- |
| Bedroom roller | `0x11`, `0x02` | `0x11`, `0x01` | — |
| Bedroom blackout | `0x11`, `0x08` | `0x12`, `0x04` | `0x11`, `0x04` |
| Living room roller | `0x13`, `0x02` | `0x13`, `0x01` | — |
| Office roller | `0x12`, `0x02` | `0x12`, `0x01` | — |
| Office blackout | `0x13`, `0x08` | `0x13`, `0x04` | `0x12`, `0x08` |

## Recovery checks

1. Identify the physical controller, I²C boards, power, and manual stop. Record
   the supported OS, runtime, and service ownership. Verify bus availability
   and channel mapping with motor outputs isolated. [Site runbook](sites.md)
2. Exercise a fake I²C adapter before reconnecting hardware. Acceptance should
   cover direction interlocks, maximum relay-on time, and de-energizing on
   timeout and injected failures. Require an observable hardware health check.
3. Expose named Home Assistant actions through an authenticated interface. Keep
   position unknown until the controller has position feedback. Check duplicate
   commands, opposite directions, and Home Assistant availability.
4. Use a supervised single-blind test after the hardware and bench checks pass.
   Record rollback and manual stop before enabling dashboard controls.
