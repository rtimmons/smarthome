# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.

The repository manages `packages/smarthome.yaml` at Lehigh. The package
defines the Kitchen Lights group with 14 Tuya Local members. The group
supports brightness and color. The Lehigh Cabin Bridge exports Kitchen
Lights as one accessory and the two FlowDec6 switches as outlets.
Review the package and the one-time live include together. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
