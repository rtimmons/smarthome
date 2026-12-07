# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.
For ordinary onboarding, follow [Lehigh device setup](../../../docs/operations/lehigh-device-setup.md)
to pair and test a compatible cabin light or outlet from the UI.

The repository manages `packages/smarthome.yaml` at Lehigh. The package
defines the Kitchen Lights group with 14 Tuya Local members. The group
supports brightness and color. The Lehigh Cabin Bridge exports Kitchen
Lights as one accessory. Dining Nook is a separate dimmable light with
white-temperature control. Cabin Light, Kitchen Fancy and the two FlowDec6
switches appear as outlets, along with Kitchen Countertop on Kitchen Foo.
Kitchen Countertop and Kitchen Seating are the strip's two enabled Home
Assistant outlets. The bridge exposes only Kitchen Countertop from the strip.
Kitchen Under Cabinet is a separate local outlet. Spiral Lamp is a separate
RGBW light. The bridge exports both individually.
Cabin Light, Kitchen Fancy and Kitchen Countertop use Tuya Local 3.1. Close
Smart Life and Geeni on the cabin LAN before restarting Home Assistant Core.
Review the package and the one-time live include together. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
