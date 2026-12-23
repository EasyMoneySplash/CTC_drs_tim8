import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  CLOSE_FORBIDDEN,
  CLOSE_UNAUTHORIZED,
  connectAuthorRequestFeed,
  decodeFeedMessage,
  feedUrl,
} from './author-requests-feed';
import type { FeedStatus } from './author-requests-feed';

import { clearAuthSession, getAccessToken, setAuthSession } from '../../shared/auth-session';
import { pendingRequest } from '../../test/author-request-fixtures';
import { FakeWebSocket } from '../../test/fake-websocket';

const TOKEN = 'header.payload.signature';

function feedMessage(requests: unknown[]): string {
  return JSON.stringify({ type: 'author_requests', requests });
}

function connect() {
  const statuses: FeedStatus[] = [];
  const updates: unknown[][] = [];

  const disconnect = connectAuthorRequestFeed({
    onRequests: (requests) => updates.push(requests),
    onStatus: (status) => statuses.push(status),
  });

  return { statuses, updates, disconnect };
}

describe('author request feed', () => {
  beforeEach(() => {
    FakeWebSocket.reset();
    vi.stubGlobal('WebSocket', FakeWebSocket);
    setAuthSession(TOKEN, 3600);
  });

  afterEach(() => {
    clearAuthSession();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('builds the WebSocket URL from the page location', () => {
    expect(feedUrl({ protocol: 'http:', host: '127.0.0.1:8080' })).toBe(
      'ws://127.0.0.1:8080/api/admin/author-requests/live',
    );
    expect(feedUrl({ protocol: 'https:', host: 'ctc.example.com' })).toBe(
      'wss://ctc.example.com/api/admin/author-requests/live',
    );
    expect(feedUrl()).toBe(`ws://${window.location.host}/api/admin/author-requests/live`);
  });

  it.each([
    [42, undefined],
    ['not json', undefined],
    ['null', undefined],
    ['{}', undefined],
    [JSON.stringify({ type: 'other', requests: [] }), undefined],
    [JSON.stringify({ type: 'author_requests', requests: [{}] }), undefined],
    [feedMessage([]), []],
  ])('decodes feed message %#', (data, expected) => {
    expect(decodeFeedMessage(data)).toEqual(expected);
  });

  it('authenticates inside the connection and delivers updates', () => {
    const { statuses, updates } = connect();
    const socket = FakeWebSocket.latest();

    expect(socket.url).not.toContain(TOKEN);
    expect(statuses).toEqual(['connecting']);

    socket.serverOpen();

    expect(socket.sent.map((data) => JSON.parse(data) as unknown)).toEqual([
      { type: 'auth', token: TOKEN },
    ]);

    socket.serverMessage('garbage');
    socket.serverMessage(feedMessage([pendingRequest]));

    expect(statuses).toEqual(['connecting', 'live']);
    expect(updates).toHaveLength(1);
    expect(updates[0]).toHaveLength(1);
  });

  it('reconnects with increasing delays after a dropped connection', () => {
    vi.useFakeTimers();

    const { statuses } = connect();

    FakeWebSocket.latest().serverClose(1006);

    expect(statuses.at(-1)).toBe('reconnecting');
    expect(FakeWebSocket.instances).toHaveLength(1);

    vi.advanceTimersByTime(1000);
    expect(FakeWebSocket.instances).toHaveLength(2);

    FakeWebSocket.latest().serverClose(1013);
    vi.advanceTimersByTime(1999);
    expect(FakeWebSocket.instances).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(FakeWebSocket.instances).toHaveLength(3);

    for (const delay of [5000, 10000, 10000]) {
      FakeWebSocket.latest().serverClose(1006);
      vi.advanceTimersByTime(delay);
    }

    expect(FakeWebSocket.instances).toHaveLength(6);

    const latest = FakeWebSocket.latest();
    latest.serverOpen();
    latest.serverMessage(feedMessage([]));
    latest.serverClose(1006);
    vi.advanceTimersByTime(1000);

    expect(FakeWebSocket.instances).toHaveLength(7);
  });

  it('stops and clears the session when the token is rejected', () => {
    vi.useFakeTimers();

    const { statuses } = connect();

    FakeWebSocket.latest().serverClose(CLOSE_UNAUTHORIZED);
    vi.advanceTimersByTime(60000);

    expect(statuses.at(-1)).toBe('unauthorized');
    expect(getAccessToken()).toBeNull();
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it('stops for users without the administrator role', () => {
    vi.useFakeTimers();

    const { statuses } = connect();

    FakeWebSocket.latest().serverClose(CLOSE_FORBIDDEN);
    vi.advanceTimersByTime(60000);

    expect(statuses.at(-1)).toBe('forbidden');
    expect(getAccessToken()).toBe(TOKEN);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it('does not connect without a session', () => {
    clearAuthSession();

    const { statuses } = connect();

    expect(statuses).toEqual(['unauthorized']);
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it('closes the connection and cancels reconnection on disconnect', () => {
    vi.useFakeTimers();

    const { disconnect } = connect();
    const socket = FakeWebSocket.latest();

    socket.serverClose(1006);
    disconnect();
    vi.advanceTimersByTime(60000);

    expect(FakeWebSocket.instances).toHaveLength(1);

    const second = connect();
    const open = FakeWebSocket.latest();

    second.disconnect();
    open.serverClose(1000);

    expect(open.closedWith).toBe(1000);
    expect(second.statuses).toEqual(['connecting']);
  });
});
