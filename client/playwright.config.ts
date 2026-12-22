import { defineConfig, devices } from '@playwright/test';

const isCI = Boolean(process.env['CI']);

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.spec.ts',

  fullyParallel: true,
  forbidOnly: true,

  retries: isCI ? 2 : 0,
  workers: isCI ? 1 : 3,

  timeout: 30000,

  expect: {
    timeout: 5000,
  },

  outputDir: 'test-results',

  reporter: [
    ['list'],
    [
      'html',
      {
        outputFolder: 'playwright-report',
        open: 'never',
      },
    ],
  ],

  use: {
    baseURL: 'http://127.0.0.1:5173',

    headless: true,

    viewport: {
      width: 1440,
      height: 900,
    },

    locale: 'sr-Latn-RS',
    timezoneId: 'Europe/Belgrade',

    actionTimeout: 10000,
    navigationTimeout: 15000,

    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    trace: 'retain-on-failure',
  },

  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1440, height: 900 },
      },
    },
    {
      name: 'firefox',
      use: {
        ...devices['Desktop Firefox'],
        viewport: { width: 1440, height: 900 },
      },
    },
    {
      name: 'webkit',
      use: {
        ...devices['Desktop Safari'],
        viewport: { width: 1440, height: 900 },
      },
    },
  ],
});
