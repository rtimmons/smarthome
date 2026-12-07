# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.

The repository manages `packages/smarthome.yaml` at Lehigh. The package
defines the Kitchen Lights group with 14 Tuya Local members. The group
supports brightness and color. The Lehigh Cabin Bridge exports Kitchen
Lights as one accessory. Dining Nook is a separate dimmable light with
white-temperature control. Cabin Light, Kitchen Fancy and the two FlowDec6
switches appear as outlets, along with Kitchen Countertop on Kitchen Foo.
Kitchen Countertop is the strip's only enabled Home Assistant control.
Kitchen Under Cabinet is a separate local outlet. Spiral Lamp is a separate
RGBW light. The bridge exports both individually.
Cabin Light, Kitchen Fancy and Kitchen Countertop use Tuya Local 3.1. Close
Smart Life and Geeni on the cabin LAN before restarting Home Assistant Core.
Review the package and the one-time live include together. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
