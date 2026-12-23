import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';

const user = {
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

function jsonBody(init: RequestInit | undefined): unknown {
  return typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
}

const userWithImage = { ...user, profile_image_key: 'abc123' };

function imageFile(type = 'image/png', size = 16): File {
  return new File([new Uint8Array(size)], 'slika.png', { type });
}

const AUTHOR_REQUESTS_URL = '/api/users/me/author-requests';

function mockFetch(...responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();

  for (const response of responses) {
    fetchMock.mockResolvedValueOnce(response);
  }

  // The author request panel has its own tests; here it always sees no request.
  vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) =>
    input === AUTHOR_REQUESTS_URL
      ? Promise.resolve(Response.json({ request: null }))
      : fetchMock(input, init),
  );

  return fetchMock;
}

function requestAt(fetchMock: ReturnType<typeof mockFetch>, index: number) {
  const call = fetchMock.mock.calls[index];

  return { url: call?.[0], init: call?.[1] };
}

async function openProfile(): Promise<void> {
  render(<App />);

  expect(await screen.findByRole('heading', { name: 'Moj profil' })).toBeVisible();
  expect(await screen.findByLabelText('Ime')).toHaveValue('Pera');
}

describe('ProfilePage', () => {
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

  it('redirects anonymous users to login', () => {
    clearAuthSession();

    render(<App />);

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  });

  it('opens the profile from the navigation', async () => {
    window.history.replaceState(null, '', '/');
    mockFetch(Response.json(user));

    render(<App />);

    await userEvent.setup().click(screen.getByRole('link', { name: 'Profil' }));

    expect(await screen.findByLabelText('Ime')).toHaveValue('Pera');
  });

  it('shows the profile data', async () => {
    const fetchMock = mockFetch(Response.json(user));

    await openProfile();

    expect(screen.getByText('Pera Perić')).toBeVisible();
    expect(screen.getByText(/Ribolovac/)).toBeVisible();
    expect(screen.getByLabelText('Email adresa')).toHaveValue('pera@example.com');
    expect(screen.getByLabelText('Pol')).toHaveValue('male');
    expect(screen.queryByRole('button', { name: 'Ukloni sliku' })).not.toBeInTheDocument();
    expect(requestAt(fetchMock, 0).url).toBe('/api/users/me');
  });

  it('links administrators to user management', async () => {
    mockFetch(Response.json({ ...user, role: 'admin' }));

    await openProfile();

    expect(screen.getByText(/Administrator/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'Upravljanje korisnicima' })).toHaveAttribute(
      'href',
      '/admin/users',
    );
    expect(screen.getByRole('link', { name: 'Zahtevi za ulogu autora' })).toHaveAttribute(
      'href',
      '/admin/author-requests',
    );
    expect(screen.queryByRole('heading', { name: 'Uloga autora' })).not.toBeInTheDocument();
  });

  it('hides user management from other roles', async () => {
    mockFetch(Response.json(user));

    await openProfile();

    expect(screen.queryByRole('link', { name: 'Upravljanje korisnicima' })).not.toBeInTheDocument();
  });

  it('shows a loading error', async () => {
    mockFetch(new Response('', { status: 503 }));

    render(<App />);

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Profil trenutno nije moguće učitati.',
    );
  });

  it('saves profile changes', async () => {
    const fetchMock = mockFetch(
      Response.json(user),
      Response.json({ ...user, first_name: 'Mika' }),
    );
    const actor = userEvent.setup();

    await openProfile();

    await actor.clear(screen.getByLabelText('Ime'));
    await actor.type(screen.getByLabelText('Ime'), 'Mika');
    await actor.click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

    expect(await screen.findByText('Profil je sačuvan.')).toBeVisible();
    expect(screen.getByText('Mika Perić')).toBeVisible();

    const { url, init } = requestAt(fetchMock, 1);

    expect(url).toBe('/api/users/me');
    expect(init?.method).toBe('PATCH');
    expect(jsonBody(init)).toMatchObject({ first_name: 'Mika' });
    expect(jsonBody(init)).not.toHaveProperty('new_password');
  });

  it('changes the password', async () => {
    const fetchMock = mockFetch(Response.json(user), Response.json(user));
    const actor = userEvent.setup();

    await openProfile();

    await actor.type(screen.getByLabelText('Trenutna lozinka'), 'OldPassword1');
    await actor.type(screen.getByLabelText('Nova lozinka'), 'NewPassword1');
    await actor.type(screen.getByLabelText('Potvrda nove lozinke'), 'NewPassword1');
    await actor.click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

    expect(await screen.findByText('Profil je sačuvan.')).toBeVisible();
    expect(screen.getByLabelText('Trenutna lozinka')).toHaveValue('');

    expect(jsonBody(requestAt(fetchMock, 1).init)).toMatchObject({
      current_password: 'OldPassword1',
      new_password: 'NewPassword1',
    });
  });

  it.each([
    {
      name: 'an empty required field',
      fill: { field: 'Ime', value: '' },
      message: 'Popuni sva obavezna polja.',
    },
    {
      name: 'a missing current password',
      fill: { field: 'Nova lozinka', value: 'NewPassword1' },
      confirmation: 'NewPassword1',
      message: 'Unesi trenutnu lozinku.',
    },
    {
      name: 'a short new password',
      fill: { field: 'Trenutna lozinka', value: 'OldPassword1' },
      message: 'Lozinka mora imati najmanje 8 karaktera.',
    },
  ])('validates $name before saving', async ({ fill, confirmation, message }) => {
    const fetchMock = mockFetch(Response.json(user));
    const actor = userEvent.setup();

    await openProfile();

    await actor.clear(screen.getByLabelText(fill.field));

    if (fill.value !== '') {
      await actor.type(screen.getByLabelText(fill.field), fill.value);
    }

    if (confirmation !== undefined) {
      await actor.type(screen.getByLabelText('Potvrda nove lozinke'), confirmation);
    }

    await actor.click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

    expect(screen.getByRole('alert')).toHaveTextContent(message);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it.each([
    { status: 409, message: 'Nalog sa ovom email adresom već postoji.' },
    { status: 403, message: 'Trenutna lozinka nije ispravna.' },
    { status: 400, message: 'Proveri unete podatke.' },
    { status: 413, message: 'Proveri unete podatke.' },
    { status: 503, message: 'Servis trenutno nije dostupan.' },
    { status: 500, message: 'Čuvanje nije uspelo.' },
  ])('displays save error $status', async ({ status, message }) => {
    mockFetch(Response.json(user), new Response('', { status }));

    await openProfile();

    await userEvent.setup().click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('displays a connection error while saving', async () => {
    const fetchMock = mockFetch(Response.json(user));
    fetchMock.mockRejectedValueOnce(new Error('Network failure'));

    await openProfile();

    await userEvent.setup().click(screen.getByRole('button', { name: 'Sačuvaj izmene' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Servis trenutno nije dostupan.');
  });

  it('uploads a profile image', async () => {
    const fetchMock = mockFetch(Response.json(user), Response.json(userWithImage));
    const file = imageFile();

    await openProfile();

    await userEvent.setup().upload(screen.getByLabelText('Promeni sliku'), file);

    expect(await screen.findByText('Slika profila je sačuvana.')).toBeVisible();
    expect(screen.getByRole('img', { name: 'Slika profila' })).toHaveAttribute(
      'src',
      `/api/users/${user.id}/image?v=abc123`,
    );

    const { url, init } = requestAt(fetchMock, 1);

    expect(url).toBe('/api/users/me/image');
    expect(init?.method).toBe('PUT');
    expect(init?.body).toBe(file);
  });

  it('rejects an invalid image before upload', async () => {
    const fetchMock = mockFetch(Response.json(user));

    await openProfile();

    await userEvent
      .setup({ applyAccept: false })
      .upload(screen.getByLabelText('Promeni sliku'), imageFile('image/gif'));

    expect(screen.getByRole('alert')).toHaveTextContent('Slika mora biti PNG, JPEG ili WEBP.');
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('displays an image upload error', async () => {
    mockFetch(Response.json(user), new Response('', { status: 415 }));

    await openProfile();

    await userEvent.setup().upload(screen.getByLabelText('Promeni sliku'), imageFile());

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Slika mora biti PNG, JPEG ili WEBP do 1 MB.',
    );
  });

  it('removes the profile image', async () => {
    const fetchMock = mockFetch(Response.json(userWithImage), Response.json(user));

    await openProfile();

    expect(screen.getByRole('img', { name: 'Slika profila' })).toBeVisible();

    await userEvent.setup().click(screen.getByRole('button', { name: 'Ukloni sliku' }));

    expect(await screen.findByText('Slika profila je uklonjena.')).toBeVisible();
    expect(screen.queryByRole('img', { name: 'Slika profila' })).not.toBeInTheDocument();
    expect(requestAt(fetchMock, 1).init?.method).toBe('DELETE');
  });

  it('displays an image removal error', async () => {
    mockFetch(Response.json(userWithImage), new Response('', { status: 503 }));

    await openProfile();

    await userEvent.setup().click(screen.getByRole('button', { name: 'Ukloni sliku' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Servis trenutno nije dostupan.');
  });

  it('ignores a profile response after leaving the page', async () => {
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
    resolve(Response.json(user));

    await Promise.resolve();
  });
});
