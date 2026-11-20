import {expect} from 'chai';
import express from 'express';
import type {Server} from 'http';
import type {AddressInfo} from 'net';
import {afterAll, beforeAll, describe, it} from 'vitest';
import {createDashboardViews} from './dashboard-views';

describe('Dashboard view routing', () => {
    let server: Server;
    let origin: string;

    beforeAll(async () => {
        const api = express.Router();
        api.all('/probe', (req, res) => res.json({
            method: req.method, body: req.body, base: req.baseUrl,
        }));
        const app = express();
        app.use(express.json());
        app.use('/fixture-ingress', createDashboardViews({api}));
        app.use(createDashboardViews({api}));
        server = await new Promise<Server>((resolve, reject) => {
            const listening = app.listen(0, '127.0.0.1', () => resolve(listening));
            listening.once('error', reject);
        });
        origin = 'http://127.0.0.1:' + (server.address() as AddressInfo).port;
    });

    afterAll(async () => {
        if (server && server.listening) {
            await new Promise<void>((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
        }
    });

    it('serves the original emoji view by default and the revised view only under /2', async () => {
        const oldHtml = await (await fetch(origin + '/')).text();
        const newHtml = await (await fetch(origin + '/2/')).text();
        expect(oldHtml).not.to.contain('control-presentation.js');
        expect(oldHtml).to.contain('js/config.js?v=7');
        expect(newHtml).to.contain('control-presentation.js');

        const oldConfig = await (await fetch(origin + '/js/config.js')).text();
        const newConfig = await (await fetch(origin + '/2/js/config.js')).text();
        expect(oldConfig).not.to.contain('GroupJoin');
        expect(newConfig).to.contain('GroupJoin');
        const oldStyles = await (await fetch(origin + '/css/styles.css')).text();
        const newStyles = await (await fetch(origin + '/2/css/styles.css')).text();
        expect(oldStyles).not.to.contain('dashboard-icon');
        expect(newStyles).to.contain('dashboard-icon');
    });

    it('shares unchanged assets and serves revised image assets within /2', async () => {
        expect(await (await fetch(origin + '/2/js/vendor/jquery.js')).text())
            .to.equal(await (await fetch(origin + '/js/vendor/jquery.js')).text());
        const icon = await fetch(origin + '/2/img/icons/v2/group-join.svg');
        expect(icon.status).to.equal(200);
        expect(icon.headers.get('content-type')).to.contain('image/svg+xml');
        expect((await fetch(origin + '/2/missing-asset.svg')).status).to.equal(404);
    });

    it('normalizes /2 with a relative redirect that preserves queries and ingress paths', async () => {
        for (const prefix of ['', '/fixture-ingress']) {
            const response = await fetch(origin + prefix + '/2?check=1', {redirect: 'manual'});
            expect(response.status).to.equal(302);
            expect(response.headers.get('location')).to.equal('2/?check=1');
            const next = new URL(response.headers.get('location')!, origin + prefix + '/2?check=1');
            expect(next.pathname).to.equal(prefix + '/2/');
            expect((await fetch(next)).status).to.equal(200);
        }
    });

    it('preserves request methods and bodies through both views and existing UI/ingress prefixes', async () => {
        for (const prefix of ['', '/2', '/ui', '/fixture-ingress', '/fixture-ingress/2']) {
            const response = await fetch(origin + prefix + '/probe', {
                method: 'POST', headers: {'content-type': 'application/json'},
                body: JSON.stringify({synthetic: 'scene-request'}),
            });
            expect(response.status).to.equal(200);
            expect(await response.json()).to.deep.equal({
                method: 'POST', body: {synthetic: 'scene-request'}, base: prefix,
            });
        }
        expect(await (await fetch(origin + '/ui/')).text()).not.to.contain('control-presentation.js');
    });
});
