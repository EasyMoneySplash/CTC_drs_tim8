import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

const EMAIL = 'user@example.com';
const PASSWORD = 'ExamplePassword123!';
const TOKEN = 'header.payload.signature';

async function mockSuccessfulLogin(page: Page): Promise<void> {
  await page.route('**/api/auth/login', async (route) => {
    expect(route.request().method()).toBe('POST');

    const body: unknown = route.request().postDataJSON();

    expect(body).toEqual({
      email: EMAIL,
      password: PASSWORD,
    });

    await route.fulfill({
      status: 200,
      json: {
        access_token: TOKEN,
        token_type: 'Bearer',
        expires_in: 3600,
      },
    });
  });
}

async function submitLogin(page: Page): Promise<void> {
  await page.getByLabel('Email adresa').fill(EMAIL);
  await page.getByLabel('Lozinka').fill(PASSWORD);

  await page
    .getByRole('button', {
      name: 'Prijavi se',
    })
    .click();
}

test('user can log in and log out', async ({ page }) => {
  await mockSuccessfulLogin(page);

  await page.route('**/api/auth/logout', async (route) => {
    expect(route.request().method()).toBe('POST');

    expect(route.request().headers()['authorization']).toBe(`Bearer ${TOKEN}`);

    await route.fulfill({
      status: 200,
      json: {
        message: 'Logged out successfully.',
      },
    });
  });

  await page.goto('/');

  await page
    .getByRole('link', {
      name: 'Prijavi se',
    })
    .click();

  await expect(page).toHaveURL(/\/login$/);

  await submitLogin(page);

  await expect(page.getByText('Uspešno ste prijavljeni.')).toBeVisible();

  await page
    .getByRole('button', {
      name: 'Odjava',
    })
    .click();

  await expect(page).toHaveURL(/\/login$/);

  await expect(page.getByRole('heading', { name: 'Prijava' })).toBeVisible();
});

test('displays failed login and lockout messages', async ({ page }) => {
  let attempts = 0;

  await page.route('**/api/auth/login', async (route) => {
    attempts += 1;

    const blocked = attempts >= 3;

    await route.fulfill({
      status: blocked ? 429 : 401,
      json: {
        error: {
          code: blocked ? 'login_blocked' : 'invalid_credentials',
          message: 'Login failed.',
        },
      },
    });
  });

  await page.goto('/login');

  await page.getByLabel('Email adresa').fill(EMAIL);

  for (const attempt of [1, 2, 3]) {
    await page.getByLabel('Lozinka').fill('WrongPassword!');

    const responsePromise = page.waitForResponse('**/api/auth/login');

    await page
      .getByRole('button', {
        name: 'Prijavi se',
      })
      .click();

    const response = await responsePromise;

    expect(response.status()).toBe(attempt === 3 ? 429 : 401);

    await expect(page.getByRole('alert')).toContainText(
      attempt === 3 ? 'Prijava je privremeno blokirana.' : 'Email ili lozinka nisu ispravni.',
    );
  }

  expect(attempts).toBe(3);
});

test('preserves the session if logout fails', async ({ page }) => {
  await mockSuccessfulLogin(page);

  await page.route('**/api/auth/logout', async (route) => {
    await route.fulfill({
      status: 503,
      json: {
        error: {
          code: 'service_unavailable',
          message: 'Service unavailable.',
        },
      },
    });
  });

  await page.goto('/login');
  await submitLogin(page);

  await page
    .getByRole('button', {
      name: 'Odjava',
    })
    .click();

  await expect(page.getByRole('alert')).toContainText('Odjava nije uspela.');

  await expect(page.getByText('Uspešno ste prijavljeni.')).toBeVisible();
});

test('does not persist the access token after refresh', async ({ page }) => {
  await mockSuccessfulLogin(page);

  await page.goto('/login');
  await submitLogin(page);

  await expect(page.getByText('Uspešno ste prijavljeni.')).toBeVisible();

  await page.reload();

  await expect(page.getByRole('link', { name: 'Prijavi se' })).toBeVisible();

  await expect(page.getByRole('button', { name: 'Odjava' })).toHaveCount(0);
});
