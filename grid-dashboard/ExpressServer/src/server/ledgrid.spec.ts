import type { Request, Response } from 'express';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { appConfig } from './config';
import { ledgrid } from './ledgrid';

const api = `${appConfig.ledgridUrl}/api/v1/automation`;
const status = {
    schema: 'ledgrid.automation-status', schema_version: 1, fresh: true,
    server_session_id: 'web-session', controller_session_id: 'wall-session',
    controller_state_revision: 7, composer_revision: 12,
    brightness: 0,
};
const accepted = {
    schema: 'ledgrid.automation-command', schema_version: 1, state: 'accepted',
    request_id: '12345678-1234-1234-1234-123456789abc', command_id: '1794593801000000001',
};
const completed = {
    ...accepted, state: 'completed', controller_session_id: 'wall-session',
    controller_state_revision: 8, reconciliation: { state: 'completed', composer_revision: 13 },
};
const afterAnimation = { ...status, controller_state_revision: 8, composer_revision: 13 };
const brightnessAccepted = {
    ...accepted, request_id: '12345678-1234-1234-1234-123456789abd', command_id: '1794593801000000002',
};
const brightnessCompleted = {
    ...brightnessAccepted, state: 'completed', controller_session_id: 'wall-session',
    controller_state_revision: 9,
};

function receiptResponse<T extends typeof accepted>(receipt: T, statusCode = 200) {
    const { command_id, ...fields } = receipt;
    const body = JSON.stringify(fields);
    return new Response(`${body.slice(0, -1)},"command_id":${command_id}}`, { status: statusCode });
}

async function requestRoute(path: string, params: Record<string, string> = {}) {
    const res = {
        set: vi.fn(),
        status: vi.fn().mockReturnThis(),
        json: vi.fn(),
    };
    const route = ledgrid.stack.find(layer => layer.route?.path === path);
    await route!.route!.stack[0].handle(
        { params } as unknown as Request,
        res as unknown as Response,
        vi.fn()
    );
    return res;
}

const start = (animation: string) => requestRoute('/ledgrid/start/:animation', { animation });

describe('LED wall animation route', () => {
    afterEach(() => vi.unstubAllGlobals());

    it.each(['rainbow', 'sparkle', 'tetris'])('plays %s at full brightness with fresh guards and waits for both commands', async animation => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse(accepted))
            .mockResolvedValueOnce(receiptResponse(completed))
            .mockResolvedValueOnce(Response.json(afterAnimation))
            .mockResolvedValueOnce(receiptResponse(brightnessAccepted, 202))
            .mockResolvedValueOnce(receiptResponse(brightnessAccepted))
            .mockResolvedValueOnce(receiptResponse(brightnessCompleted));
        vi.stubGlobal('fetch', fetch);

        const res = await start(animation);

        const resultUrl = `${api}/commands/${accepted.request_id}?wait_seconds=2`;
        const brightnessResultUrl = `${api}/commands/${brightnessAccepted.request_id}?wait_seconds=2`;
        expect(fetch.mock.calls.map(([url]) => url)).toEqual([
            `${api}/status`, `${api}/commands`, resultUrl, resultUrl,
            `${api}/status`, `${api}/commands`, brightnessResultUrl, brightnessResultUrl,
        ]);
        const write = fetch.mock.calls[1][1]!;
        expect(write.method).toBe('POST');
        expect(JSON.parse(write.body as string)).toEqual({
            action: 'play_content', content_id: `animation:python:${animation}:v1`,
            expected_server_session_id: 'web-session', expected_controller_session_id: 'wall-session',
            expected_controller_state_revision: 7, expected_composer_revision: 12,
            expires_at: expect.any(Number),
        });
        const brightnessWrite = fetch.mock.calls[5][1]!;
        expect(brightnessWrite.method).toBe('POST');
        expect(JSON.parse(brightnessWrite.body as string)).toEqual({
            action: 'set_device_state', brightness: 255,
            expected_server_session_id: 'web-session', expected_controller_session_id: 'wall-session',
            expected_controller_state_revision: 8, expires_at: expect.any(Number),
        });
        expect(res.json).toHaveBeenCalledWith({ success: true, command_id: brightnessAccepted.command_id });
        expect(res.set).toHaveBeenCalledWith('Cache-Control', 'no-store');
    });

    it('leaves the wall untouched for an unknown picker or stale status', async () => {
        const fetch = vi.fn().mockResolvedValue(Response.json({ ...status, fresh: false }));
        vi.stubGlobal('fetch', fetch);
        expect((await start('unknown')).status).toHaveBeenCalledWith(400);
        expect(fetch).not.toHaveBeenCalled();

        expect((await start('rainbow')).status).toHaveBeenCalledWith(502);
        expect(fetch).toHaveBeenCalledTimes(1);
    });

    it('surfaces a reconciliation conflict without repeating the write', async () => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse({
                ...completed, reconciliation: { state: 'conflict', error: 'Composer changed' },
            }));
        vi.stubGlobal('fetch', fetch);

        const res = await start('sparkle');

        expect(res.status).toHaveBeenCalledWith(502);
        expect(res.json).toHaveBeenCalledWith({ error: 'Composer changed' });
        expect(fetch).toHaveBeenCalledTimes(3);
    });

    it.each([
        { server_session_id: 'new-web-session' },
        { controller_session_id: 'new-wall-session' },
        { controller_state_revision: 9 },
        { composer_revision: 14 },
    ])('does not raise brightness after an intervening change: %j', async change => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse(completed))
            .mockResolvedValueOnce(Response.json({ ...afterAnimation, ...change }));
        vi.stubGlobal('fetch', fetch);

        const res = await start('tetris');

        expect(res.status).toHaveBeenCalledWith(502);
        expect(res.json).toHaveBeenCalledWith({
            error: 'LED wall changed after animation selection; brightness was not sent',
        });
        expect(fetch).toHaveBeenCalledTimes(4);
    });

    it('does not raise brightness when status becomes stale after animation selection', async () => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse(completed))
            .mockResolvedValueOnce(Response.json({ ...afterAnimation, fresh: false }));
        vi.stubGlobal('fetch', fetch);

        expect((await start('rainbow')).json).toHaveBeenCalledWith({
            error: 'LED wall has no fresh controller status',
        });
        expect(fetch).toHaveBeenCalledTimes(4);
    });

    it('reports a brightness failure without resending either command', async () => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse(completed))
            .mockResolvedValueOnce(Response.json(afterAnimation))
            .mockResolvedValueOnce(receiptResponse(brightnessAccepted, 202))
            .mockResolvedValueOnce(receiptResponse({ ...brightnessCompleted, state: 'failed', error: 'Brightness rejected' }));
        vi.stubGlobal('fetch', fetch);

        const res = await start('sparkle');

        expect(res.status).toHaveBeenCalledWith(502);
        expect(res.json).toHaveBeenCalledWith({ error: 'Brightness rejected' });
        expect(fetch.mock.calls.filter(([, options]) => options?.method === 'POST')).toHaveLength(2);
        expect(fetch).toHaveBeenCalledTimes(6);
    });

    it('stops playback without raising brightness', async () => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse(completed));
        vi.stubGlobal('fetch', fetch);

        const res = await requestRoute('/ledgrid/stop');

        expect(JSON.parse(fetch.mock.calls[1][1]!.body as string)).toMatchObject({
            action: 'set_device_state', power: false,
        });
        expect(JSON.parse(fetch.mock.calls[1][1]!.body as string)).not.toHaveProperty('brightness');
        expect(fetch).toHaveBeenCalledTimes(3);
        expect(res.json).toHaveBeenCalledWith({ success: true, command_id: accepted.command_id });
    });

    it('distinguishes command IDs that round to the same JavaScript number', async () => {
        const fetch = vi.fn<typeof globalThis.fetch>()
            .mockResolvedValueOnce(Response.json(status))
            .mockResolvedValueOnce(receiptResponse(accepted, 202))
            .mockResolvedValueOnce(receiptResponse({ ...completed, command_id: '1794593801000000002' }));
        vi.stubGlobal('fetch', fetch);

        expect((await start('rainbow')).json).toHaveBeenCalledWith({
            error: 'LED wall returned a mismatched command receipt',
        });
    });
});
