# Testing

From `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check app tests
```

From `frontend`:

```powershell
npm.cmd test
npm.cmd run lint
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run e2e
```

Backend tests create an isolated temporary SQLite database and private uploads directory, force local inference mode, and exercise actual HTTP routes and background LangGraph tasks. The suite covers auth/refresh replay, validation, profiles, document bytes, skill aliases/evidence credit, transparent weighted scores, deduplicated jobs, learning evidence, interview feedback, application events, persistent memory, idempotent graph replay, owner isolation and account deletion.

Playwright launches isolated backend/frontend servers with `.e2e-data`, uses a generated synthetic PDF fixture, and performs the full candidate journey through visible controls. It checks profile and draft persistence after browser refresh, interview completion, dark theme, mobile layout and separation of two browser accounts. Browser screenshots are written to `docs/screenshots/`; traces for failures go to ignored test-results. Do not use the real user's account for tests.

Set `E2E_BASE_URL=http://localhost:8095` to exercise the existing Docker deployment instead of starting SQLite test servers. This creates explicitly synthetic test accounts in that deployment; remove them after verification or use a dedicated test deployment.

Optional inference and embedding models are not downloaded in CI. Their behavior depends on the selected model/server; verify provider configuration and resource limits separately. Live provider availability is not required for CI. The manual-import workflow remains independently testable.

Isolated browser servers use ports 8109 (API) and 5189 (UI). Windows tests use installed Microsoft Edge; Linux CI installs Playwright Chromium. The browser journey deletes its synthetic accounts after verification.

`scripts/verify_deployment.py` checks real PostgreSQL APIs. Its `--verify-restart` mode verifies saved state after a backend restart, then deletes its synthetic account. `scripts/verify_models.py --ollama` checks the installed small Qwen model; `--embeddings` checks cached MiniLM embeddings offline. Neither test inserts production sample data or requires paid APIs.

GitHub Actions runs Python 3.12/Node 24, both test suites, lint/build, the browser journey, and both Docker builds. Local test results and Docker verification are tracked in DEVELOPMENT_STATUS.md.
