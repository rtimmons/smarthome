# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.

The outdoor plug pilot supplies `packages/smarthome.yaml`, the only
configuration file the repository manages at Lehigh. The package defines the
Lehigh Cabin Bridge and exports the two verified FlowDec6 Tuya Local switches
as outlets. Review the package and the one-time live include together. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
