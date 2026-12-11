# Deployment

## Local deployment with PostgreSQL

1. Create `.env`, set a random signing secret and a URL-safe PostgreSQL password.
2. Run `docker compose config --quiet` and `docker compose up --build -d`.
3. Open `http://localhost:8095`. Register an account, upload a document and import an actual opportunity.
4. Check `docker compose ps` and `docker compose logs backend` for health and workflow errors.

PostgreSQL includes pgvector; the baseline and vector migrations run at startup. SQL and graph checkpoints persist in PostgreSQL. The private upload directory has a separate named volume. Redis has append-only persistence. Only the frontend's loopback port is published; database and Redis ports remain private to the Compose network.

## Public hosting

This repository has a local deployment configuration; no public service is provisioned automatically. For a public deployment, provide a TLS reverse proxy, set `APP_ENV=production`, `COOKIE_SECURE=true`, a strong `SECRET_KEY` and exact allowed origins. Persist and back up both SQL and uploaded files. Keep credentials in a secret manager, never Git. Apply gateway rate limits, request timeouts, log redaction, dependency updates and your retention policy.

Run one API process/replica with the current database-backed recovery and per-user workflow lock design. Before horizontal scaling, add distributed job claiming and locking or a dedicated Redis worker queue; process-local locks alone do not serialize multiple API replicas. API startup migrations should become a dedicated deployment job when scaling.

The Nginx frontend adds a restrictive CSP, blocks framing, proxies `/api/`, disables SSE buffering and serves SPA history routes. It does not expose the private upload directory. If a deployment ingress changes, test cookie attributes, refresh, file downloads and owner isolation again.

## Backups and restarts

Use `pg_dump` and coordinated upload-volume backups. Keep the signing key stable across restarts. `docker compose restart backend` preserves candidate state and graph checkpoints. Queued/running workflows are recovered from SQL and durable graph state. `docker compose down` keeps named volumes; `down -v` destroys career data and is not a routine restart command.

Do not publish a real resume in screenshots, CI artifacts, test fixtures or logs. The repository screenshots use a synthetic browser-test account. No production accounts are seeded.

## Release verification

Run backend tests/lint, frontend tests/build and the browser journey. Build both images, migrate a fresh PostgreSQL database, test the candidate flow, restart the backend, verify persistence, then inspect owner isolation. See DEVELOPMENT_STATUS for checks actually completed in this environment and any limits.
