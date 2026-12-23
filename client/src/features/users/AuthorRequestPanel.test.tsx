import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';
import { pendingRequest } from '../../test/author-request-fixtures';

const AUTHOR_REQUESTS_URL = '/api/users/me/author-requests';

const angler = {
  id: '6f1c9f5e-3f43-4f3e-9d43-0b7d6f2a1c11',
  first_name: 'Pera',
  last_name: 'Perić',
  email: 'pera@example.com',
  date_of_birth: '2000-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Bulevar oslobođenja',
  street_number: '12a',
  profile_image_key: null,
  role: 'angler',
  created_at: '2026-12-22T10:30:00+00:00',
};

const rejectedRequest = {
  ...pendingRequest,
  status: 'rejected',
  rejection_reason: 'Nedostaju podaci o iskustvu.',
  decided_at: '2026-12-23T11:00:00+00:00',
};

function mockRequests(...responses: Response[]) {
  const requestsMock = vi.fn<typeof fetch>();

  for (const response of responses) {
    requestsMock.mockResolvedValueOnce(response);
  }

  vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) =>
    input === AUTHOR_REQUESTS_URL
      ? requestsMock(input, init)
      : Promise.resolve(Response.json(angler)),
  );

  return requestsMock;
}

async function openPanel(): Promise<void> {
  render(<App />);

  expect(await screen.findByRole('heading', { name: 'Uloga autora' })).toBeVisible();
}

describe('AuthorRequestPanel', () => {
  beforeEach(() => {
    clearAuthSession();
    setAuthSession('header.payload.signature', 60);
    window.history.replaceState(null, '', '/profile');
  });

  afterEach(() => {
    cleanup();
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('sends a request for the author role', async () => {
    const requestsMock = mockRequests(
      Response.json({ request: null }),
      Response.json(pendingRequest, { status: 201 }),
    );

    await openPanel();

    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Zatraži ulogu autora' }));

    expect(await screen.findByText(/čeka odluku administratora/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Zatraži ulogu autora' })).not.toBeInTheDocument();
    expect(requestsMock.mock.calls[1]?.[1]?.method).toBe('POST');
  });

  it('shows a pending request without a new request button', async () => {
    mockRequests(Response.json({ request: pendingRequest }));

    await openPanel();

    expect(await screen.findByText(/čeka odluku administratora/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Zatraži ulogu autora' })).not.toBeInTheDocument();
  });

  it('shows the rejection reason and allows a new request', async () => {
    mockRequests(Response.json({ request: rejectedRequest }));

    await openPanel();

    expect(await screen.findByText(/Nedostaju podaci o iskustvu\./)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Zatraži ulogu autora' })).toBeVisible();
  });

  it('allows a new request after the author role was removed', async () => {
    mockRequests(Response.json({ request: { ...pendingRequest, status: 'approved' } }));

    await openPanel();

    expect(await screen.findByRole('button', { name: 'Zatraži ulogu autora' })).toBeVisible();
    expect(screen.queryByText(/čeka odluku administratora/)).not.toBeInTheDocument();
  });

  it('shows a loading error', async () => {
    mockRequests(new Response('', { status: 503 }));

    await openPanel();

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Status zahteva trenutno nije moguće učitati.',
    );
  });

  it.each([
    { status: 409, message: 'Zahtev već čeka odluku' },
    { status: 503, message: 'Servis trenutno nije dostupan.' },
    { status: 500, message: 'Slanje zahteva nije uspelo.' },
  ])('displays request error $status', async ({ status, message }) => {
    mockRequests(Response.json({ request: null }), new Response('', { status }));

    await openPanel();

    await userEvent
      .setup()
      .click(await screen.findByRole('button', { name: 'Zatraži ulogu autora' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('is not shown to authors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn<typeof fetch>().mockResolvedValue(Response.json({ ...angler, role: 'author' })),
    );

    render(<App />);

    expect(await screen.findByLabelText('Ime')).toHaveValue('Pera');
    expect(screen.queryByRole('heading', { name: 'Uloga autora' })).not.toBeInTheDocument();
  });

  it('ignores the status after leaving the page', async () => {
    let resolve: (response: Response) => void = () => undefined;

    vi.stubGlobal('fetch', (input: RequestInfo | URL) =>
      input === AUTHOR_REQUESTS_URL
        ? new Promise<Response>((done) => {
            resolve = done;
          })
        : Promise.resolve(Response.json(angler)),
    );

    const { unmount } = render(<App />);

    expect(await screen.findByRole('heading', { name: 'Uloga autora' })).toBeVisible();

    unmount();
    resolve(Response.json({ request: null }));

    await Promise.resolve();
  });
});
