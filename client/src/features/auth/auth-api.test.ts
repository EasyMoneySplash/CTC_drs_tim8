import { afterEach, describe, expect, it, vi } from 'vitest';

import { login, logout } from './auth-api';

import { clearAuthSession, getAccessToken, setAuthSession } from '../../shared/auth-session';

const validLogin = {
  access_token: 'header.payload.signature',
  token_type: 'Bearer',
  expires_in: 3600,
};

describe('authentication API', () => {
  afterEach(() => {
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('stores the token after successful login', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(validLogin)));

    const result = await login('user@example.com', 'password');

    expect(result.ok).toBe(true);
    expect(getAccessToken()).toBe(validLogin.access_token);
  });

  it('does not create a session after failed login', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 429 })));

    const result = await login('user@example.com', 'password');

    expect(result).toEqual({
      ok: false,
      code: 'http_error',
      status: 429,
    });

    expect(getAccessToken()).toBeNull();
  });

  it.each([
    null,
    'invalid',
    {},
    { access_token: 'a.b.c' },
    { access_token: 'a.b.c', token_type: 'Bearer' },
    { ...validLogin, access_token: 123 },
    { ...validLogin, access_token: 'a'.repeat(4097) },
    { ...validLogin, access_token: 'invalid-token' },
    { ...validLogin, token_type: 'Other' },
    { ...validLogin, expires_in: '3600' },
    { ...validLogin, expires_in: 1.5 },
    { ...validLogin, expires_in: 0 },
    { ...validLogin, expires_in: 86401 },
  ])('rejects an invalid login response', async (body) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(body)));

    const result = await login('user@example.com', 'password');

    expect(result.ok).toBe(false);
    expect(getAccessToken()).toBeNull();
  });

  it('clears the session after successful logout', async () => {
    setAuthSession('test-token', 60);

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({
          message: 'Logged out successfully.',
        }),
      ),
    );

    expect((await logout()).ok).toBe(true);
    expect(getAccessToken()).toBeNull();
  });

  it('handles an already invalidated session', async () => {
    setAuthSession('test-token', 60);

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 401 })));

    expect((await logout()).ok).toBe(true);
    expect(getAccessToken()).toBeNull();
  });

  it('preserves the session if logout fails', async () => {
    setAuthSession('test-token', 60);

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })));

    expect((await logout()).ok).toBe(false);
    expect(getAccessToken()).toBe('test-token');
  });

  it('handles logout without an active session', async () => {
    const fetchMock = vi.fn();

    vi.stubGlobal('fetch', fetchMock);

    expect((await logout()).ok).toBe(true);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([null, 123, {}, { message: false }])(
    'rejects an invalid logout response',
    async (body) => {
      setAuthSession('test-token', 60);

      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(body)));

      expect((await logout()).ok).toBe(false);
    },
  );
});
