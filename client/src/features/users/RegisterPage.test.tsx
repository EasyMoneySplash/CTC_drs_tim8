import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';

const validUser = {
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

async function fillForm(options: { confirmation?: string } = {}): Promise<void> {
  const user = userEvent.setup();

  await user.type(screen.getByLabelText('Ime'), 'Pera');
  await user.type(screen.getByLabelText('Prezime'), 'Perić');
  await user.type(screen.getByLabelText('Email adresa'), 'pera@example.com');
  await user.type(screen.getByLabelText('Lozinka'), 'ExamplePassword123!');
  await user.type(
    screen.getByLabelText('Potvrda lozinke'),
    options.confirmation ?? 'ExamplePassword123!',
  );
  await user.type(screen.getByLabelText('Datum rođenja'), '2000-05-17');
  await user.selectOptions(screen.getByLabelText('Pol'), 'male');
  await user.type(screen.getByLabelText('Država'), 'Srbija');
  await user.type(screen.getByLabelText('Ulica'), 'Bulevar oslobođenja');
  await user.type(screen.getByLabelText('Broj'), '12a');
}

async function submit(): Promise<void> {
  await userEvent.setup().click(screen.getByRole('button', { name: 'Registruj se' }));
}

describe('RegisterPage', () => {
  beforeEach(() => {
    clearAuthSession();
    window.history.replaceState(null, '', '/register');
  });

  afterEach(() => {
    cleanup();
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('navigates to registration from the home page', async () => {
    window.history.replaceState(null, '', '/');

    render(<App />);

    await userEvent.setup().click(screen.getByRole('link', { name: 'Registruj se' }));

    expect(screen.getByRole('heading', { name: 'Registracija' })).toBeVisible();
  });

  it('registers a new user', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(validUser, { status: 201 }));

    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await fillForm();
    await submit();

    expect(await screen.findByRole('heading', { name: 'Nalog je kreiran' })).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('Registracija je uspešna.');
    expect(fetchMock).toHaveBeenCalledOnce();

    await userEvent.setup().click(screen.getByRole('link', { name: 'Idi na prijavu' }));

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  });

  it('validates the form before sending it', async () => {
    const fetchMock = vi.fn();

    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await submit();

    expect(screen.getByRole('alert')).toHaveTextContent('Popuni sva obavezna polja.');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('rejects a different password confirmation', async () => {
    const fetchMock = vi.fn();

    vi.stubGlobal('fetch', fetchMock);

    render(<App />);

    await fillForm({ confirmation: 'OtherPassword123!' });
    await submit();

    expect(screen.getByRole('alert')).toHaveTextContent('Lozinke se ne poklapaju.');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    { status: 409, message: 'Nalog sa ovom email adresom već postoji.' },
    { status: 400, message: 'Proveri unete podatke.' },
    { status: 413, message: 'Proveri unete podatke.' },
    { status: 503, message: 'Servis trenutno nije dostupan.' },
    { status: 500, message: 'Registracija nije uspela.' },
  ])('displays registration error $status', async ({ status, message }) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status })));

    render(<App />);

    await fillForm();
    await submit();

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('displays a connection error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network failure')));

    render(<App />);

    await fillForm();
    await submit();

    expect(await screen.findByRole('alert')).toHaveTextContent('Servis trenutno nije dostupan.');
  });

  it('redirects authenticated users', async () => {
    setAuthSession('header.payload.signature', 60);

    render(<App />);

    expect(await screen.findByText('Uspešno ste prijavljeni.')).toBeVisible();
  });

  it('links to the login page', async () => {
    render(<App />);

    await userEvent.setup().click(screen.getByRole('link', { name: 'Prijavi se' }));

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  });
});
