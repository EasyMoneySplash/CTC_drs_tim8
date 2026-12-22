import { afterEach, describe, expect, it, vi } from 'vitest';
import { requestJson } from './api';

const decode = (value: unknown): string | undefined =>
  typeof value === 'string' ? value : undefined;

describe('requestJson', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('decodes a successful response', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json('ok'));
    vi.stubGlobal('fetch', fetchMock);
    const result = await requestJson('/api/test', decode);
    expect(result).toEqual({ ok: true, data: 'ok' });
    expect(fetchMock).toHaveBeenCalledExactlyOnceWith('/api/test', {
      redirect: 'error',
      cache: 'no-store',
    });
  });

  it('rejects unexpected response data', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(123)));
    expect(await requestJson('/api/test', decode)).toEqual({
      ok: false,
      code: 'invalid_response',
      status: 200,
    });
  });

  it('handles HTTP errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 403 })));
    expect(await requestJson('/api/test', decode)).toEqual({
      ok: false,
      code: 'http_error',
      status: 403,
    });
  });

  it('handles connection failures', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('unavailable')));
    expect(await requestJson('/api/test', decode)).toEqual({
      ok: false,
      code: 'request_failed',
      status: 0,
    });
  });

  it.each([
    '/other',
    'https://ctc.invalid/api/test',
    '/api/../escape',
    '/api/%2e%2e/escape',
    '/api/\\escape',
  ] as const)('rejects %s', async (path) => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    expect(await requestJson(path, decode)).toEqual({
      ok: false,
      code: 'invalid_path',
      status: 0,
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
