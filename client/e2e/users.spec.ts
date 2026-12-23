import { expect, test } from '@playwright/test';
import type { Page, WebSocketRoute } from '@playwright/test';

const PASSWORD = 'ExamplePassword123!';
const TOKEN = 'header.payload.signature';
const FEED = '**/api/admin/author-requests/live';

const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=',
  'base64',
);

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

const admin = {
  ...angler,
  id: '0b1e4c7a-2d6f-4a3b-9c8d-7e6f5a4b3c2d',
  first_name: 'Ana',
  last_name: 'Admin',
  email: 'ana@example.com',
  role: 'admin',
};

const otherAngler = {
  ...angler,
  id: '0d9f3c2a-8b7e-4c1d-9a6f-5e4d3c2b1a00',
  first_name: 'Mika',
  last_name: 'Mikić',
  email: 'mika@example.com',
};

function pendingRequest(user: typeof angler) {
  return {
    id: `${user.id.slice(0, 8)}-1111-4111-8111-111111111111`,
    status: 'pending',
    rejection_reason: null,
    created_at: '2026-12-23T10:00:00+00:00',
    decided_at: null,
    user: {
      id: user.id,
      first_name: user.first_name,
      last_name: user.last_name,
      email: user.email,
    },
  };
}

function feedMessage(requests: unknown[]): string {
  return JSON.stringify({ type: 'author_requests', requests });
}

async function logIn(page: Page, user: typeof angler): Promise<void> {
  await page.route('**/api/auth/login', async (route) => {
    await route.fulfill({
      status: 200,
      json: {
        access_token: TOKEN,
        token_type: 'Bearer',
        expires_in: 3600,
      },
    });
  });

  await page.route('**/api/users/me', async (route) => {
    expect(route.request().headers()['authorization']).toBe(`Bearer ${TOKEN}`);

    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, json: user });
      return;
    }

    await route.fallback();
  });

  await page.goto('/login');
  await page.getByLabel('Email adresa').fill(user.email);
  await page.getByLabel('Lozinka').fill(PASSWORD);

  await page
    .getByRole('button', {
      name: 'Prijavi se',
    })
    .click();

  await expect(page.getByText('Uspešno ste prijavljeni.')).toBeVisible();

  // The access token lives in memory, so navigation stays inside the application.
  await page.getByRole('link', { name: 'Profil' }).click();

  await expect(page.getByRole('heading', { name: 'Moj profil' })).toBeVisible();
}

async function openFeed(page: Page): Promise<WebSocketRoute> {
  let resolveSocket: (socket: WebSocketRoute) => void = () => undefined;
  const opened = new Promise<WebSocketRoute>((resolve) => {
    resolveSocket = resolve;
  });

  await page.routeWebSocket(FEED, (ws) => {
    ws.onMessage((message) => {
      // The token must arrive inside the connection, never in the URL.
      expect(ws.url()).not.toContain(TOKEN);
      expect(JSON.parse(String(message))).toEqual({ type: 'auth', token: TOKEN });

      resolveSocket(ws);
    });
  });

  await page.getByRole('link', { name: 'Zahtevi za ulogu autora' }).click();

  return opened;
}

test('visitor registers a new angler account', async ({ page }) => {
  await page.route('**/api/auth/register', async (route) => {
    expect(route.request().method()).toBe('POST');

    expect(route.request().headers()['authorization']).toBeUndefined();

    expect(route.request().postDataJSON()).toEqual({
      first_name: 'Pera',
      last_name: 'Perić',
      email: 'pera@example.com',
      password: PASSWORD,
      date_of_birth: '2000-05-17',
      gender: 'male',
      country: 'Srbija',
      street: 'Bulevar oslobođenja',
      street_number: '12a',
    });

    await route.fulfill({ status: 201, json: angler });
  });

  await page.goto('/');

  await page
    .getByRole('link', {
      name: 'Registracija',
    })
    .click();

  await page.getByLabel('Ime', { exact: true }).fill('Pera');
  await page.getByLabel('Prezime').fill('Perić');
  await page.getByLabel('Email adresa').fill('  Pera@Example.com ');
  await page.getByLabel('Datum rođenja').fill('2000-05-17');
  await page.getByLabel('Pol').selectOption('male');
  await page.getByLabel('Država').fill('Srbija');
  await page.getByLabel('Ulica').fill('Bulevar oslobođenja');
  await page.getByLabel('Broj').fill('12a');
  await page.getByLabel('Lozinka', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Potvrda lozinke').fill(PASSWORD);

  await page
    .getByRole('button', {
      name: 'Registruj se',
    })
    .click();

  await expect(page.getByRole('heading', { name: 'Nalog je kreiran' })).toBeVisible();

  await page
    .getByRole('link', {
      name: 'Idi na prijavu',
    })
    .click();

  await expect(page.getByRole('heading', { name: 'Prijava' })).toBeVisible();
});

test('registration reports an email that is already in use', async ({ page }) => {
  await page.route('**/api/auth/register', async (route) => {
    await route.fulfill({
      status: 409,
      json: {
        error: {
          code: 'email_taken',
          message: 'Email is already registered.',
        },
      },
    });
  });

  await page.goto('/register');

  await page.getByLabel('Ime', { exact: true }).fill('Pera');
  await page.getByLabel('Prezime').fill('Perić');
  await page.getByLabel('Email adresa').fill('pera@example.com');
  await page.getByLabel('Datum rođenja').fill('2000-05-17');
  await page.getByLabel('Pol').selectOption('male');
  await page.getByLabel('Država').fill('Srbija');
  await page.getByLabel('Ulica').fill('Bulevar oslobođenja');
  await page.getByLabel('Broj').fill('12a');
  await page.getByLabel('Lozinka', { exact: true }).fill(PASSWORD);
  await page.getByLabel('Potvrda lozinke').fill(PASSWORD);

  await page
    .getByRole('button', {
      name: 'Registruj se',
    })
    .click();

  await expect(page.getByRole('alert')).toBeVisible();

  await expect(page.getByRole('heading', { name: 'Registracija' })).toBeVisible();
});

test('user edits the profile and the profile image', async ({ page }) => {
  type ProfileUser = Omit<typeof angler, 'profile_image_key'> & {
    profile_image_key: string | null;
  };

  let current: ProfileUser = { ...angler };

  await page.route('**/api/users/me', async (route) => {
    if (route.request().method() !== 'PATCH') {
      await route.fallback();
      return;
    }

    expect(route.request().postDataJSON()).toMatchObject({ first_name: 'Petar' });

    current = { ...current, first_name: 'Petar' };

    await route.fulfill({ status: 200, json: current });
  });

  await page.route('**/api/users/me/image', async (route) => {
    const method = route.request().method();

    if (method === 'PUT') {
      expect(route.request().headers()['content-type']).toBe('image/png');

      current = { ...current, profile_image_key: 'v1' };
    } else {
      expect(method).toBe('DELETE');

      current = { ...current, profile_image_key: null };
    }

    await route.fulfill({ status: 200, json: current });
  });

  await page.route(`**/api/users/${angler.id}/image?v=v1`, async (route) => {
    await route.fulfill({ status: 200, contentType: 'image/png', body: PNG });
  });

  await page.route('**/api/users/me/author-requests', async (route) => {
    await route.fulfill({ status: 200, json: { request: null } });
  });

  await logIn(page, angler);

  await expect(page.getByLabel('Ime', { exact: true })).toHaveValue('Pera');
  await expect(page.getByText('Ribolovac · član od')).toBeVisible();

  await page.getByLabel('Ime', { exact: true }).fill('Petar');

  await page
    .getByRole('button', {
      name: 'Sačuvaj izmene',
    })
    .click();

  await expect(page.getByText('Profil je sačuvan.')).toBeVisible();
  await expect(page.getByText('Petar Perić')).toBeVisible();

  await page.getByLabel('Promeni sliku').setInputFiles({
    name: 'avatar.png',
    mimeType: 'image/png',
    buffer: PNG,
  });

  await expect(page.getByText('Slika profila je sačuvana.')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Slika profila' })).toBeVisible();

  await page
    .getByRole('button', {
      name: 'Ukloni sliku',
    })
    .click();

  await expect(page.getByText('Slika profila je uklonjena.')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Slika profila' })).toHaveCount(0);
});

test('angler requests the author role', async ({ page }) => {
  let requested = false;

  await page.route('**/api/users/me/author-requests', async (route) => {
    if (route.request().method() === 'POST') {
      requested = true;

      await route.fulfill({ status: 201, json: pendingRequest(angler) });
      return;
    }

    await route.fulfill({ status: 200, json: { request: null } });
  });

  await logIn(page, angler);

  await page
    .getByRole('button', {
      name: 'Zatraži ulogu autora',
    })
    .click();

  await expect(page.getByText(/čeka odluku administratora/)).toBeVisible();

  await expect(page.getByRole('button', { name: 'Zatraži ulogu autora' })).toHaveCount(0);

  expect(requested).toBe(true);
});

test('administrator lists and deletes users', async ({ page }) => {
  let users = [admin, angler, otherAngler];

  await page.route('**/api/admin/users', async (route) => {
    await route.fulfill({ status: 200, json: { users } });
  });

  await page.route(`**/api/admin/users/${angler.id}`, async (route) => {
    expect(route.request().method()).toBe('DELETE');

    users = users.filter((user) => user.id !== angler.id);

    await route.fulfill({ status: 200, json: { message: 'User deleted.' } });
  });

  await logIn(page, admin);

  await page.getByRole('link', { name: 'Upravljanje korisnicima' }).click();

  await expect(page.getByRole('heading', { name: 'Korisnici' })).toBeVisible();
  await expect(page.getByText('mika@example.com')).toBeVisible();

  await expect(page.getByRole('button', { name: 'Obriši korisnika Ana Admin' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Obriši korisnika Pera Perić' }).click();
  await page.getByRole('button', { name: 'Potvrdi brisanje korisnika Pera Perić' }).click();

  await expect(page.getByText('Nalog pera@example.com je obrisan.')).toBeVisible();
  await expect(page.getByText('mika@example.com')).toBeVisible();
});

test('administrator decides author requests in real time', async ({ page }) => {
  const decisions: unknown[] = [];

  await page.route('**/api/admin/author-requests/*', async (route) => {
    expect(route.request().method()).toBe('PATCH');

    const body: unknown = route.request().postDataJSON();
    decisions.push(body);

    const approved = decisions.length === 1;
    const request = pendingRequest(approved ? angler : otherAngler);

    await route.fulfill({
      status: 200,
      json: {
        ...request,
        status: approved ? 'approved' : 'rejected',
        rejection_reason: approved ? null : 'Nedostaju podaci o iskustvu.',
        decided_at: '2026-12-23T11:00:00+00:00',
      },
    });
  });

  await logIn(page, admin);

  const feed = await openFeed(page);

  feed.send(feedMessage([]));

  await expect(page.getByText('Uživo')).toBeVisible();
  await expect(page.getByText('Nema zahteva koji čekaju odluku.')).toBeVisible();

  // New requests appear without reloading the page.
  feed.send(feedMessage([pendingRequest(angler)]));
  await expect(page.getByRole('listitem', { name: 'Pera Perić' })).toBeVisible();

  feed.send(feedMessage([pendingRequest(angler), pendingRequest(otherAngler)]));
  await expect(page.getByRole('listitem', { name: 'Mika Mikić' })).toBeVisible();

  await page.getByRole('button', { name: 'Odobri zahtev korisnika Pera Perić' }).click();

  await expect(page.getByText('Zahtev korisnika Pera Perić je odobren.')).toBeVisible();
  await expect(page.getByRole('listitem', { name: 'Pera Perić' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Odbij zahtev korisnika Mika Mikić' }).click();

  await page
    .getByRole('button', {
      name: 'Potvrdi odbijanje',
    })
    .click();

  await expect(page.getByRole('alert')).toContainText('Unesi razlog odbijanja');

  await page.getByLabel('Razlog odbijanja').fill('Nedostaju podaci o iskustvu.');

  await page
    .getByRole('button', {
      name: 'Potvrdi odbijanje',
    })
    .click();

  await expect(page.getByText('Zahtev korisnika Mika Mikić je odbijen.')).toBeVisible();

  expect(decisions).toEqual([
    { decision: 'approve' },
    { decision: 'reject', reason: 'Nedostaju podaci o iskustvu.' },
  ]);
});

test('live feed reconnects and ends a revoked session', async ({ page }) => {
  const sockets: WebSocketRoute[] = [];

  await logIn(page, admin);

  await page.routeWebSocket(FEED, (ws) => {
    sockets.push(ws);

    ws.onMessage(() => {
      ws.send(feedMessage([pendingRequest(angler)]));
    });
  });

  await page.getByRole('link', { name: 'Zahtevi za ulogu autora' }).click();

  await expect(page.getByRole('listitem', { name: 'Pera Perić' })).toBeVisible();

  await sockets[0]?.close({ code: 1011 });

  await expect(page.getByText('Veza je prekinuta, ponovno povezivanje...')).toBeVisible();
  await expect(page.getByText('Uživo')).toBeVisible();

  expect(sockets).toHaveLength(2);

  await sockets[1]?.close({ code: 4401 });

  await expect(page.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Odjava' })).toHaveCount(0);
});

test('protected user pages require a login', async ({ page }) => {
  for (const path of ['/profile', '/admin/users', '/admin/author-requests']) {
    await page.goto(path);

    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: 'Prijava' })).toBeVisible();
  }
});
