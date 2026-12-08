# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.
For ordinary onboarding, follow [Lehigh device setup](../../../docs/operations/lehigh-device-setup.md)
to pair and test a compatible cabin light or outlet from the UI.

The repository manages `packages/smarthome.yaml` at Lehigh. **Kitchen Lights**
includes 14 Tuya Local fixtures and the four confirmed kitchen lamp outlets.
**Inside Lights** also includes Dining Nook, Spiral Lamp, Cabin Light and
Bedroom Closet. Both groups are on the paired Lehigh Cabin Bridge. The
bridge offers independent access to the named outlets and the **Yard Lights**
switch. For group membership, room ownership and Siri controls, see the
[multi-site runbook](../../../docs/operations/sites.md#lehigh-configuration-and-recovery).
Cabin Light, Kitchen Fancy and Kitchen Countertop use Tuya Local 3.1. Close
Smart Life and Geeni on the cabin LAN before restarting Home Assistant Core.
Review the package and the one-time live include together. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
