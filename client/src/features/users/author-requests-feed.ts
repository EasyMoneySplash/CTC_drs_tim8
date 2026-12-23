import { clearAuthSession, getAccessToken } from '../../shared/auth-session';

import { decodeAuthorRequestList } from './author-requests-api';
import type { AuthorRequest } from './author-requests-api';

export type FeedStatus = 'connecting' | 'live' | 'reconnecting' | 'unauthorized' | 'forbidden';

export interface FeedHandlers {
  onRequests: (requests: AuthorRequest[]) => void;
  onStatus: (status: FeedStatus) => void;
}

export const FEED_PATH = '/api/admin/author-requests/live';

export const CLOSE_UNAUTHORIZED = 4401;
export const CLOSE_FORBIDDEN = 4403;

export const RECONNECT_DELAYS_MS = [1000, 2000, 5000, 10000] as const;

export function feedUrl(location: Pick<Location, 'protocol' | 'host'> = window.location): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';

  return `${scheme}://${location.host}${FEED_PATH}`;
}

export function decodeFeedMessage(data: unknown): AuthorRequest[] | undefined {
  if (typeof data !== 'string') {
    return undefined;
  }

  try {
    const payload: unknown = JSON.parse(data);

    if (typeof payload !== 'object' || payload === null || !('type' in payload)) {
      return undefined;
    }

    return payload.type === 'author_requests' ? decodeAuthorRequestList(payload) : undefined;
  } catch {
    return undefined;
  }
}

function reconnectDelay(attempt: number): number {
  return RECONNECT_DELAYS_MS[Math.min(attempt, RECONNECT_DELAYS_MS.length - 1)] ?? 10000;
}

export function connectAuthorRequestFeed(handlers: FeedHandlers): () => void {
  let socket: WebSocket | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let attempts = 0;
  let stopped = false;

  function connect(): void {
    const token = getAccessToken();

    if (token === null) {
      handlers.onStatus('unauthorized');
      return;
    }

    handlers.onStatus(attempts === 0 ? 'connecting' : 'reconnecting');

    const ws = new WebSocket(feedUrl());
    socket = ws;

    ws.addEventListener('open', () => {
      // The token travels inside the connection, never in the URL or server logs.
      ws.send(JSON.stringify({ type: 'auth', token }));
    });

    ws.addEventListener('message', (event: MessageEvent) => {
      const data: unknown = event.data;
      const requests = decodeFeedMessage(data);

      if (requests !== undefined) {
        attempts = 0;
        handlers.onStatus('live');
        handlers.onRequests(requests);
      }
    });

    ws.addEventListener('close', (event: CloseEvent) => {
      socket = null;

      if (stopped) {
        return;
      }

      if (event.code === CLOSE_UNAUTHORIZED) {
        clearAuthSession(token);
        handlers.onStatus('unauthorized');
        return;
      }

      if (event.code === CLOSE_FORBIDDEN) {
        handlers.onStatus('forbidden');
        return;
      }

      handlers.onStatus('reconnecting');
      timer = setTimeout(connect, reconnectDelay(attempts));
      attempts += 1;
    });
  }

  connect();

  return () => {
    stopped = true;
    clearTimeout(timer);
    socket?.close(1000);
  };
}
