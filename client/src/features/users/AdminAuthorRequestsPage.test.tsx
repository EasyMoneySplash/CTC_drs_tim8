import { act, cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { CLOSE_FORBIDDEN, CLOSE_UNAUTHORIZED } from './author-requests-feed';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';
import { pendingRequest, secondPendingRequest } from '../../test/author-request-fixtures';
import { FakeWebSocket } from '../../test/fake-websocket';

function jsonBody(init: RequestInit | undefined): unknown {
  return typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
}

function pushRequests(requests: unknown[]): void {
  act(() => {
    FakeWebSocket.latest().serverMessage(JSON.stringify({ type: 'author_requests', requests }));
  });
}

function mockFetch(...responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();

  for (const response of responses) {
    fetchMock.mockResolvedValueOnce(response);
  }

  vi.stubGlobal('fetch', fetchMock);

  return fetchMock;
}

async function openPage(requests: unknown[] = [pendingRequest, secondPendingRequest]) {
  render(<App />);

  expect(screen.getByRole('heading', { name: 'Zahtevi za ulogu autora' })).toBeVisible();
  expect(screen.getByText('Povezivanje...')).toBeVisible();

  act(() => {
    FakeWebSocket.latest().serverOpen();
  });

  pushRequests(requests);

  expect(await screen.findByText('Uživo')).toBeVisible();
}

describe('AdminAuthorRequestsPage', () => {
  beforeEach(() => {
    FakeWebSocket.reset();
    vi.stubGlobal('WebSocket', FakeWebSocket);
    clearAuthSession();
    setAuthSession('header.payload.signature', 3600);
    window.history.replaceState(null, '', '/admin/author-requests');
  });

  afterEach(() => {
    cleanup();
    clearAuthSession();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('redirects anonymous users to login', () => {
    clearAuthSession();

    render(<App />);

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it('shows pending requests in real time', async () => {
    await openPage([pendingRequest]);

    expect(screen.getByRole('listitem', { name: 'Pera Perić' })).toBeVisible();

    pushRequests([pendingRequest, secondPendingRequest]);

    expect(await screen.findByRole('listitem', { name: 'Mika Mikić' })).toBeVisible();
    expect(screen.getByText('mika@example.com')).toBeVisible();

    pushRequests([]);

    expect(await screen.findByText('Nema zahteva koji čekaju odluku.')).toBeVisible();
  });

  it('approves a request', async () => {
    const fetchMock = mockFetch(Response.json({ ...pendingRequest, status: 'approved' }));

    await openPage();

    await userEvent
      .setup()
      .click(screen.getByRole('button', { name: 'Odobri zahtev korisnika Pera Perić' }));

    expect(await screen.findByText('Zahtev korisnika Pera Perić je odobren.')).toBeVisible();
    expect(screen.queryByRole('listitem', { name: 'Pera Perić' })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls[0]?.[0]).toBe(`/api/admin/author-requests/${pendingRequest.id}`);
    expect(jsonBody(fetchMock.mock.calls[0]?.[1])).toEqual({ decision: 'approve' });
  });

  it('rejects a request with a reason', async () => {
    const fetchMock = mockFetch(
      Response.json({ ...pendingRequest, status: 'rejected', rejection_reason: 'Razlog' }),
    );
    const actor = userEvent.setup();

    await openPage();

    await actor.click(screen.getByRole('button', { name: 'Odbij zahtev korisnika Pera Perić' }));

    const card = screen.getByRole('listitem', { name: 'Pera Perić' });

    await actor.click(within(card).getByRole('button', { name: 'Potvrdi odbijanje' }));

    expect(screen.getByRole('alert')).toHaveTextContent('Unesi razlog odbijanja');
    expect(fetchMock).not.toHaveBeenCalled();

    await actor.type(within(card).getByLabelText('Razlog odbijanja'), '  Nedostaju podaci. ');
    await actor.click(within(card).getByRole('button', { name: 'Potvrdi odbijanje' }));

    expect(await screen.findByText('Zahtev korisnika Pera Perić je odbijen.')).toBeVisible();
    expect(jsonBody(fetchMock.mock.calls[0]?.[1])).toEqual({
      decision: 'reject',
      reason: 'Nedostaju podaci.',
    });
  });

  it('cancels a rejection', async () => {
    await openPage();

    const actor = userEvent.setup();

    await actor.click(screen.getByRole('button', { name: 'Odbij zahtev korisnika Pera Perić' }));
    await actor.type(screen.getByLabelText('Razlog odbijanja'), 'Nešto');
    await actor.click(screen.getByRole('button', { name: 'Otkaži' }));

    expect(screen.queryByLabelText('Razlog odbijanja')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Odbij zahtev korisnika Pera Perić' })).toBeVisible();
  });

  it.each([
    { status: 409, message: 'Zahtev je već obrađen.', removed: true },
    { status: 404, message: 'Zahtev više ne postoji.', removed: true },
    { status: 400, message: 'Unesi razlog odbijanja.', removed: false },
    { status: 403, message: 'Nemaš dozvolu za ovu akciju.', removed: false },
    { status: 503, message: 'Servis trenutno nije dostupan.', removed: false },
    { status: 500, message: 'Čuvanje odluke nije uspelo.', removed: false },
  ])('displays decision error $status', async ({ status, message, removed }) => {
    mockFetch(new Response('', { status }));

    await openPage();

    await userEvent
      .setup()
      .click(screen.getByRole('button', { name: 'Odobri zahtev korisnika Pera Perić' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.queryAllByRole('listitem', { name: 'Pera Perić' })).toHaveLength(removed ? 0 : 1);
  });

  it('shows reconnection after a dropped connection', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    await openPage();

    act(() => {
      FakeWebSocket.latest().serverClose(1006);
    });

    expect(screen.getByText('Veza je prekinuta, ponovno povezivanje...')).toBeVisible();
    expect(screen.getByRole('listitem', { name: 'Pera Perić' })).toBeVisible();

    act(() => {
      vi.advanceTimersByTime(1000);
    });

    expect(FakeWebSocket.instances).toHaveLength(2);

    act(() => {
      FakeWebSocket.latest().serverOpen();
    });

    pushRequests([secondPendingRequest]);

    expect(await screen.findByText('Uživo')).toBeVisible();
    expect(screen.queryByRole('listitem', { name: 'Pera Perić' })).not.toBeInTheDocument();
  });

  it('tells non-administrators the page is not available', async () => {
    await openPage();

    act(() => {
      FakeWebSocket.latest().serverClose(CLOSE_FORBIDDEN);
    });

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Ova stranica je dostupna samo administratoru.',
    );
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
  });

  it('sends the user to login when the session is revoked', async () => {
    await openPage();

    act(() => {
      FakeWebSocket.latest().serverClose(CLOSE_UNAUTHORIZED);
    });

    expect(await screen.findByRole('heading', { name: 'Prijava' })).toBeVisible();
  });

  it('closes the connection when leaving the page', async () => {
    await openPage();

    const socket = FakeWebSocket.latest();

    cleanup();

    expect(socket.closedWith).toBe(1000);
  });
});
