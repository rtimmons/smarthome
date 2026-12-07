# Cabin Home Assistant configuration

This directory belongs to Lehigh. Use `SITE=lehigh just site-info` for the
verified Lenovo endpoint and private paths.

After the outdoor plug pilot, the first deployment may manage only
`packages/smarthome.yaml` as a cabin-specific package. Its one-time live
include, exact candidate payload, and separate cabin HomeKit export need review
before deployment. Keep Newark configuration and live cabin state at their
respective sites. Follow the
[Lehigh configuration and recovery procedure](../../../docs/operations/sites.md#lehigh-configuration-and-recovery)
before writing to the cabin.
