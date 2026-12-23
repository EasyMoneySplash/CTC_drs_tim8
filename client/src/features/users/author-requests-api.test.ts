import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  createAuthorRequest,
  decideAuthorRequest,
  decodeAuthorRequest,
  decodeAuthorRequestList,
  decodeMyAuthorRequest,
  getMyAuthorRequest,
  listAuthorRequests,
} from './author-requests-api';

import { pendingRequest } from '../../test/author-request-fixtures';

function jsonBody(init: RequestInit | undefined): unknown {
  return typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
}

function stubFetch(body: unknown) {
  const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json(body));

  vi.stubGlobal('fetch', fetchMock);

  return fetchMock;
}

describe('author requests API', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('decodes a request', () => {
    expect(decodeAuthorRequest(pendingRequest)).toEqual({
      id: pendingRequest.id,
      status: 'pending',
      rejectionReason: null,
      createdAt: pendingRequest.created_at,
      decidedAt: null,
      user: {
        id: pendingRequest.user.id,
        firstName: 'Pera',
        lastName: 'Perić',
        email: 'pera@example.com',
      },
    });
  });

  it.each([
    null,
    'text',
    {},
    { ...pendingRequest, user: null },
    { ...pendingRequest, status: 'unknown' },
    { ...pendingRequest, rejection_reason: 5 },
    { ...pendingRequest, decided_at: 5 },
    { ...pendingRequest, user: { ...pendingRequest.user, email: 5 } },
  ])('rejects an invalid request %#', (value) => {
    expect(decodeAuthorRequest(value)).toBeUndefined();
  });

  it.each([null, {}, { requests: 'x' }, { requests: [{}] }])(
    'rejects an invalid request list %#',
    (value) => {
      expect(decodeAuthorRequestList(value)).toBeUndefined();
    },
  );

  it('decodes the current user request wrapper', () => {
    expect(decodeMyAuthorRequest({ request: null })).toBeNull();
    expect(decodeMyAuthorRequest({ request: pendingRequest })?.id).toBe(pendingRequest.id);
    expect(decodeMyAuthorRequest({})).toBeUndefined();
    expect(decodeMyAuthorRequest(null)).toBeUndefined();
    expect(decodeMyAuthorRequest({ request: {} })).toBeUndefined();
  });

  it('loads the current user request', async () => {
    const fetchMock = stubFetch({ request: pendingRequest });

    const result = await getMyAuthorRequest();

    expect(result.ok && result.data?.status).toBe('pending');
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/users/me/author-requests');
  });

  it('reports an invalid current request response', async () => {
    stubFetch({ unexpected: true });

    expect(await getMyAuthorRequest()).toEqual({
      ok: false,
      code: 'invalid_response',
      status: 200,
    });
  });

  it('creates a request', async () => {
    const fetchMock = stubFetch(pendingRequest);

    expect((await createAuthorRequest()).ok).toBe(true);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe('POST');
  });

  it('lists requests with an optional status filter', async () => {
    const fetchMock = stubFetch({ requests: [pendingRequest] });

    await listAuthorRequests();
    await listAuthorRequests('pending');

    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      '/api/admin/author-requests',
      '/api/admin/author-requests?status=pending',
    ]);
  });

  it('sends decisions', async () => {
    const fetchMock = stubFetch(pendingRequest);

    await decideAuthorRequest(pendingRequest.id, 'approve', 'ignored');
    await decideAuthorRequest(pendingRequest.id, 'reject', '  Razlog  ');
    await decideAuthorRequest(pendingRequest.id, 'reject');

    expect(fetchMock.mock.calls[0]?.[0]).toBe(`/api/admin/author-requests/${pendingRequest.id}`);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe('PATCH');
    expect(fetchMock.mock.calls.map((call) => jsonBody(call[1]))).toEqual([
      { decision: 'approve' },
      { decision: 'reject', reason: 'Razlog' },
      { decision: 'reject', reason: '' },
    ]);
  });
});
