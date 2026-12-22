import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  clearAuthSession,
  getAccessToken,
  getAuthSession,
  setAuthSession,
  subscribeAuthSession,
} from './auth-session';

describe('auth session', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    clearAuthSession();
    vi.useRealTimers();
  });

  it('starts without a session', () => {
    expect(getAuthSession()).toBeNull();
    expect(getAccessToken()).toBeNull();
  });

  it('stores and clears a session', () => {
    setAuthSession('test-token', 3600);

    expect(getAccessToken()).toBe('test-token');
    expect(getAuthSession()?.expiresAt).toBe(Date.now() + 3600000);

    clearAuthSession();

    expect(getAccessToken()).toBeNull();
  });

  it('automatically expires a session', () => {
    setAuthSession('test-token', 1);

    vi.advanceTimersByTime(1000);

    expect(getAuthSession()).toBeNull();
    expect(getAccessToken()).toBeNull();
  });

  it('does not return a token after its expiration time', () => {
    setAuthSession('test-token', 1);

    vi.setSystemTime(Date.now() + 2000);

    expect(getAccessToken()).toBeNull();
  });

  it('preserves a newer session', () => {
    setAuthSession('old-token', 1);
    setAuthSession('new-token', 60);

    clearAuthSession('old-token');

    vi.advanceTimersByTime(1000);

    expect(getAccessToken()).toBe('new-token');
  });

  it('notifies and unsubscribes listeners', () => {
    const listener = vi.fn();
    const unsubscribe = subscribeAuthSession(listener);

    setAuthSession('test-token', 60);
    clearAuthSession('test-token');

    expect(listener).toHaveBeenCalledTimes(2);

    unsubscribe();

    setAuthSession('new-token', 60);

    expect(listener).toHaveBeenCalledTimes(2);
  });
});
