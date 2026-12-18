import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const baseURL = process.env.RAG_TEST_URL || 'http://127.0.0.1:8766'
export default defineConfig({
  testDir: './e2e',
  testMatch: ['workspace.spec.ts', 'document-management.spec.ts'],
  workers: 1,
  use: {
    baseURL,
    channel: process.env.RAG_BROWSER_CHANNEL || undefined,
  },
  webServer: process.env.RAG_TEST_URL ? undefined : {
    command: process.env.RAG_TEST_PYTHON
      ? `"${process.env.RAG_TEST_PYTHON}" scripts/serve_frontend_tests.py`
      : 'python scripts/serve_frontend_tests.py',
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    url: baseURL + '/api/health',
    reuseExistingServer: false,
  },
})
