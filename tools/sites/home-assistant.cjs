// Shared by the TypeScript HA client and standalone Node maintenance tools.
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const runner = path.join(__dirname, 'run');
let cached;

function context() {
  const selection = process.env.SITE ?? 'newark';
  const state = process.env.SMARTHOME_STATE_DIR ?? '';
  if (!cached || cached.site !== selection || cached.state !== state) {
    const value = JSON.parse(execFileSync('bash', [runner, 'show'], {encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe']}));
    cached = {site: selection, state, value};
  }
  return cached.value;
}

function verify(options) {
  const ctx = context();
  if (!ctx.ha_commissioned) throw new Error(`${ctx.site}: HA is uncommissioned; see sites/registry.json`);
  if (options.host !== ctx.ha_host || options.server !== ctx.ha_server) {
    throw new Error('HA connection override does not match the selected SITE');
  }
  if (process.env.HASS_SSH_IDENTITY && path.resolve(process.env.HASS_SSH_IDENTITY) !== ctx.ha_ssh_identity) {
    // The established checkout link and its external target name the same key.
    const candidate = process.env.HASS_SSH_IDENTITY;
    if (!fs.existsSync(candidate) || fs.realpathSync(candidate) !== fs.realpathSync(ctx.ha_ssh_identity)) {
      throw new Error('HA identity override does not match the selected SITE');
    }
  }
  if (ctx.site !== 'newark' && process.env.HASS_TOKEN) {
    throw new Error('Ambient HASS_TOKEN is Newark-only; cabin authentication must use its dedicated SSH identity');
  }
  if (!fs.existsSync(ctx.ha_ssh_identity)) {
    throw new Error(`${ctx.site}: dedicated HA key missing; run SITE=${ctx.site} just ha-ssh-key-create, then ask Ryan to run the human-only ha-ssh-key-copy for that site`);
  }
  // Verify once per process/context; registry loops can issue hundreds of API
  // calls. Context is invalidated when SITE or the external state root changes.
  if (!cached.dnsVerified) {
    execFileSync('bash', [runner, 'verify-ha-dns'], {stdio: ['ignore', 'pipe', 'pipe']});
    cached.dnsVerified = true;
  }
  return ctx;
}

function requireNewark() {
  if (context().site !== 'newark') throw new Error('This device catalog belongs to SITE=newark only');
  execFileSync('bash', [runner, 'require-newark'], {stdio: ['ignore', 'pipe', 'pipe']});
}

module.exports = {context, verify, requireNewark};
