import { expect, test } from '@playwright/test';

test('loads the built application without runtime errors', async ({ page }) => {
  const errors: string[] = [];

  page.on('pageerror', (error) => {
    errors.push(error.message);
  });

  const response = await page.goto('/');

  expect(response?.status()).toBe(200);
  await expect(page).toHaveTitle('CTC');
  await expect(page.getByRole('heading', { level: 1, name: 'CTC' })).toBeVisible();
  await expect(page.getByText('Catch Trade Connect')).toBeVisible();
  expect(errors).toEqual([]);
});
