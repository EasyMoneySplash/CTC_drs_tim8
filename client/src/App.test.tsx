import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from './App';

import { clearAuthSession, getAccessToken, setAuthSession } from './shared/auth-session';

async function submitCredentials(): Promise<void> {
  const user = userEvent.setup();

  await user.type(screen.getByLabelText('Email adresa'), 'user@example.com');

  await user.type(screen.getByLabelText('Lozinka'), 'ExamplePassword123!');

  await user.click(screen.getByRole('button', { name: 'Prijavi se' }));
}

describe('App', () => {
  beforeEach(() => {
    clearAuthSession();
    window.history.replaceState(null, '', '/');
  });

  afterEach(() => {
    cleanup();
    clearAuthSession();
    vi.unstubAllGlobals();
  });

  it('renders the application identity', () => {
    render(<App />);

    expect(screen.getByRole('main')).toBeInTheDocument();

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'CTC',
      }),
    ).toBeVisible();

    expect(screen.getByText('Catch Trade Connect')).toBeVisible();
  });

  it('navigates to the login page', async () => {
    const user = userEvent.setup();

    render(<App />);

    await user.click(screen.getByRole('link', { name: 'Prijavi se' }));

    expect(screen.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  });

  it('redirects after successful login', async () => {
    window.history.replaceState(null, '', '/login');

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({
          access_token: 'header.payload.signature',
          token_type: 'Bearer',
          expires_in: 3600,
        }),
      ),
    );

    render(<App />);

    await submitCredentials();

    expect(await screen.findByText('Uspešno ste prijavljeni.')).toBeVisible();

    expect(screen.getByRole('button', { name: 'Odjava' })).toBeVisible();
  });

  it.each([
    {
      status: 401,
      message: 'Email ili lozinka nisu ispravni.',
    },
    {
      status: 429,
      message: 'Prijava je privremeno blokirana.',
    },
    {
      status: 400,
      message: 'Proveri unete podatke.',
    },
    {
      status: 413,
      message: 'Proveri unete podatke.',
    },
    {
      status: 503,
      message: 'Servis trenutno nije dostupan.',
    },
    {
      status: 500,
      message: 'Prijava nije uspela.',
    },
  ])('displays login error $status', async ({ status, message }) => {
    window.history.replaceState(null, '', '/login');

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status })));

    render(<App />);

    await submitCredentials();

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
  });

  it('displays a connection error', async () => {
    window.history.replaceState(null, '', '/login');

    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Network failure')));

    render(<App />);

    await submitCredentials();

    expect(await screen.findByRole('alert')).toHaveTextContent('Servis trenutno nije dostupan.');
  });

  it('logs out and returns to the login page', async () => {
    setAuthSession('header.payload.signature', 60);

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({
          message: 'Logged out successfully.',
        }),
      ),
    );

    const user = userEvent.setup();

    render(<App />);

    await user.click(screen.getByRole('button', { name: 'Odjava' }));

    expect(
      await screen.findByRole('heading', {
        name: 'Prijava',
      }),
    ).toBeVisible();

    expect(getAccessToken()).toBeNull();
  });

  it('displays an error when logout fails', async () => {
    setAuthSession('header.payload.signature', 60);

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })));

    const user = userEvent.setup();

    render(<App />);

    await user.click(screen.getByRole('button', { name: 'Odjava' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Odjava nije uspela.');

    expect(getAccessToken()).not.toBeNull();
  });

  it('redirects authenticated users from login', async () => {
    setAuthSession('header.payload.signature', 60);

    window.history.replaceState(null, '', '/login');

    render(<App />);

    expect(await screen.findByText('Uspešno ste prijavljeni.')).toBeVisible();
  });

  it('displays a not found page', () => {
    window.history.replaceState(null, '', '/unknown');

    render(<App />);

    expect(
      screen.getByRole('heading', {
        name: 'Stranica nije pronađena',
      }),
    ).toBeVisible();
  });
});
