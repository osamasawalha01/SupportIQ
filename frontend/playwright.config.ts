import { defineConfig } from '@playwright/test'

const localChannel = process.env.SUPPORTIQ_PLAYWRIGHT_CHANNEL

export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 15_000,
  use: { channel: localChannel },
})
