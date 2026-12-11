import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'
const root = resolve(import.meta.dirname, '..')
const dataDir = resolve(root, '.e2e-data')
export default defineConfig({
  expect: { timeout: 15000 },
  testDir: './e2e', fullyParallel: false, workers: 1, timeout: 180000,
  use: { baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5189', channel: process.platform === 'win32' ? 'msedge' : undefined, headless: true, trace: 'retain-on-failure', viewport: { width: 1440, height: 1000 } },
  webServer: process.env.E2E_BASE_URL ? undefined : [
    { command: process.platform === 'win32' ? '"..\\.venv\\Scripts\\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8109' : 'python -m uvicorn app.main:app --host 127.0.0.1 --port 8109', cwd: '../backend', url: 'http://127.0.0.1:8109/api/health', reuseExistingServer: false, timeout: 90000, env: { DATA_DIR: dataDir, DATABASE_URL: 'sqlite:///' + dataDir.replaceAll('\\', '/') + '/e2e.db', SECRET_KEY: 'e2e-test-secret-key-at-least-32-characters', LLM_PROVIDER: 'local', EMBEDDING_MODEL: '' } },
    { command: 'npm run dev -- --port 5189', url: 'http://127.0.0.1:5189', reuseExistingServer: false, timeout: 60000, env: { API_TARGET: 'http://127.0.0.1:8109' } }
  ]
})
