import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const baseURL = 'http://127.0.0.1:8767'
export default defineConfig({
  testDir: './e2e',
  testMatch: 'streaming-stop.spec.ts',
  workers: 1,
  use: { baseURL, channel: process.env.RAG_BROWSER_CHANNEL || undefined },
  webServer: {
    command: process.env.RAG_TEST_PYTHON
      ? `"${process.env.RAG_TEST_PYTHON}" scripts/serve_streaming_e2e.py`
      : 'python scripts/serve_streaming_e2e.py',
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    url: baseURL + '/api/health',
    reuseExistingServer: false,
  },
})
