import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  use: {
    ...(process.env.PW_CHROME ? { launchOptions: { executablePath: process.env.PW_CHROME } } : {}),
    baseURL: process.env.CRYOROUTE_URL ?? 'http://127.0.0.1:8513/cryoroute/', viewport: { width: 1440, height: 900 } },
  reporter: 'list',
})
