# Agents — MongoDB

- See repo guidance: `../AGENTS.md`.
- Port: 27017 (local dev).
- Setup/start: `just setup` installs MongoDB via Homebrew and prepares `data/`; `just start` runs `mongod` with the local data dir.
- Tests: none defined.
- Container/deploy: `just ha-addon` / `SITE=newark just deploy` use `talos` to build and ship the add-on.
- Newark uses MongoDB 8.3.18 with feature compatibility version (FCV) 8.2. Treat an FCV change as separate work. Rehearse binary changes with a protected cold backup and use that backup with its original image for rollback.
