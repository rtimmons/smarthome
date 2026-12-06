'use strict';

// Loaded only by the temporary checkout's direct Node entrypoint tests.
const fs = require('node:fs');
function block(tool) {
  return function () {
    fs.appendFileSync(process.env.FIXTURE_EVENTS, JSON.stringify({ tool }) + '\n');
    throw new Error('Offline entrypoint fixture blocked ' + tool);
  };
}

global.fetch = block('fetch');
require('node:net').Socket.prototype.connect = block('socket.connect');
require('node:dgram').createSocket = block('dgram.createSocket');
for (const name of ['http', 'https']) {
  const module = require('node:' + name);
  module.request = block(name + '.request');
  module.get = block(name + '.get');
}
const dns = require('node:dns');
for (const name of ['lookup', 'resolve', 'resolve4', 'resolve6', 'reverse']) {
  dns[name] = block('dns.' + name);
  dns.promises[name] = block('dns.promises.' + name);
}
