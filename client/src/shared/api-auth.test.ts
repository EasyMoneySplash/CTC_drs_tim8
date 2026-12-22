import { afterEach, describe, expect, it, vi } from 'vitest';

import { requestJson } from './api';
import { clearAuthSession, getAccessToken, setAuthSession } from './auth-session';

const decode = (value: unknown): string | undefined =>
  typeof value === 'string' ? value : undefined;

describe('authenticated HTTP client', () => {
  afterEach(() => {
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('automatically adds the authorization header', async () => {
    setAuthSession('test-token', 60);

    const fetchMock = vi.fn((_path: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers);

      expect(headers.get('Authorization')).toBe('Bearer test-token');

      return Promise.resolve(Response.json('ok'));
    });

    vi.stubGlobal('fetch', fetchMock);

    expect(await requestJson('/api/test', decode)).toEqual({
      ok: true,
      data: 'ok',
    });

    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('does not send the token when authentication is disabled', async () => {
    setAuthSession('test-token', 60);

    const fetchMock = vi.fn((_path: string, init?: RequestInit) => {
      expect(new Headers(init?.headers).get('Authorization')).toBeNull();

      return Promise.resolve(Response.json('ok'));
    });

    vi.stubGlobal('fetch', fetchMock);

    await requestJson(
      '/api/test',
      decode,
      {
        headers: { Authorization: 'Bearer unwanted-token' },
      },
      { includeAuth: false },
    );

    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('clears the session after HTTP 401', async () => {
    setAuthSession('test-token', 60);

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 401 })));

    await requestJson('/api/test', decode);

    expect(getAccessToken()).toBeNull();
  });

  it('does not clear a newer session after an old request fails', async () => {
    setAuthSession('old-token', 60);

    vi.stubGlobal(
      'fetch',
      vi.fn(() => {
        setAuthSession('new-token', 60);

        return Promise.resolve(new Response('', { status: 401 }));
      }),
    );

    await requestJson('/api/test', decode);

    expect(getAccessToken()).toBe('new-token');
  });
});
