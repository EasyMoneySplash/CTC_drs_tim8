import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';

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

const author = {
  ...angler,
  id: '0d9f3c2a-8b7e-4c1d-9a6f-5e4d3c2b1a00',
  first_name: 'Mika',
  last_name: 'Mikić',
  email: 'mika@example.com',
  role: 'author',
};

const admin = {
  ...angler,
  id: '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d',
  first_name: 'Ana',
  last_name: 'Anić',
  email: 'ana@example.com',
  role: 'admin',
};

function mockFetch(...responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();

  for (const response of responses) {
    fetchMock.mockResolvedValueOnce(response);
  }

  vi.stubGlobal('fetch', fetchMock);

  return fetchMock;
}

async function openUsers(): Promise<void> {
  render(<App />);

  expect(await screen.findByRole('heading', { name: 'Korisnici' })).toBeVisible();
  expect(await screen.findByRole('table')).toBeVisible();
}

describe('AdminUsersPage', () => {
  beforeEach(() => {
    clearAuthSession();
    setAuthSession('header.payload.signature', 60);
    window.history.replaceState(null, '', '/admin/users');
  });

  afterEach(() => {
    cleanup();
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('redirects anonymous users to login', () => {
    clearAuthSession();

    render(<App />);

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  });

  it('lists all users', async () => {
    const fetchMock = mockFetch(Response.json({ users: [admin, angler, author] }));

    await openUsers();

    expect(screen.getByText('Ukupno korisnika: 3')).toBeVisible();
    expect(screen.getAllByRole('row')).toHaveLength(4);

    const authorRow = screen.getByRole('row', { name: /Mika Mikić/ });

    expect(within(authorRow).getByText('mika@example.com')).toBeVisible();
    expect(within(authorRow).getByText('Autor')).toBeVisible();
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/admin/users');
  });

  it('does not offer deleting administrators', async () => {
    mockFetch(Response.json({ users: [admin, angler] }));

    await openUsers();

    const adminRow = screen.getByRole('row', { name: /Ana Anić/ });

    expect(within(adminRow).queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Obriši korisnika Pera Perić' })).toBeVisible();
  });

  it.each([
    { status: 403, message: 'Ova stranica je dostupna samo administratoru.' },
    { status: 503, message: 'Korisnike trenutno nije moguće učitati.' },
  ])('shows loading error $status', async ({ status, message }) => {
    mockFetch(new Response('', { status }));

    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('deletes a user after confirmation', async () => {
    const fetchMock = mockFetch(
      Response.json({ users: [angler, author] }),
      Response.json({ message: 'User deleted successfully.' }),
    );
    const actor = userEvent.setup();

    await openUsers();

    await actor.click(screen.getByRole('button', { name: 'Obriši korisnika Pera Perić' }));

    expect(fetchMock).toHaveBeenCalledOnce();

    await actor.click(
      screen.getByRole('button', { name: 'Potvrdi brisanje korisnika Pera Perić' }),
    );

    expect(await screen.findByText('Nalog pera@example.com je obrisan.')).toBeVisible();
    expect(screen.queryByRole('row', { name: /Pera Perić/ })).not.toBeInTheDocument();
    expect(screen.getByText('Ukupno korisnika: 1')).toBeVisible();
    expect(fetchMock.mock.calls[1]?.[0]).toBe(`/api/admin/users/${angler.id}`);
    expect(fetchMock.mock.calls[1]?.[1]?.method).toBe('DELETE');
  });

  it('cancels a deletion', async () => {
    const fetchMock = mockFetch(Response.json({ users: [angler] }));
    const actor = userEvent.setup();

    await openUsers();

    await actor.click(screen.getByRole('button', { name: 'Obriši korisnika Pera Perić' }));
    await actor.click(screen.getByRole('button', { name: 'Otkaži' }));

    expect(screen.getByRole('button', { name: 'Obriši korisnika Pera Perić' })).toBeVisible();
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it.each([
    { status: 409, message: 'Ovaj nalog nije moguće obrisati.', remains: true },
    { status: 403, message: 'Nemaš dozvolu za ovu akciju.', remains: true },
    { status: 503, message: 'Servis trenutno nije dostupan.', remains: true },
    { status: 500, message: 'Brisanje nije uspelo.', remains: true },
    { status: 404, message: 'Korisnik više ne postoji.', remains: false },
  ])('displays delete error $status', async ({ status, message, remains }) => {
    mockFetch(Response.json({ users: [angler] }), new Response('', { status }));
    const actor = userEvent.setup();

    await openUsers();

    await actor.click(screen.getByRole('button', { name: 'Obriši korisnika Pera Perić' }));
    await actor.click(
      screen.getByRole('button', { name: 'Potvrdi brisanje korisnika Pera Perić' }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.queryAllByRole('row', { name: /Pera Perić/ })).toHaveLength(remains ? 1 : 0);
  });

  it('ignores the user list after leaving the page', async () => {
    let resolve: (response: Response) => void = () => undefined;

    vi.stubGlobal(
      'fetch',
      vi.fn<typeof fetch>().mockReturnValue(
        new Promise<Response>((done) => {
          resolve = done;
        }),
      ),
    );

    const { unmount } = render(<App />);

    expect(screen.getByText('Učitavanje...')).toBeVisible();

    unmount();
    resolve(Response.json({ users: [] }));

    await Promise.resolve();
  });
});
