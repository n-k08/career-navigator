# Development status

Updated: 11 December 2026 (Asia/Kolkata).

Current phase: Phase 10 complete for local deployment. Core phases 1–9 are implemented and verified.

## Completed features
- FastAPI, JWT access tokens, rotating refresh cookies, scrypt password hashes.
- Normalized SQLAlchemy schema and Alembic baseline/vector migrations.
- User-owned profiles and preferences; authenticated and scoped APIs.
- Resume parsing, job adapters, explainable matching, learning, interview and application services.
- Conditional LangGraph workflows with disk checkpoints and idempotent database side effects.
- All ten React workspace views, dark/light themes, responsive navigation, real dashboard values and analytics.
- Validated PDF/DOCX uploads, source-backed profile extraction, quality checks, fact-based role-specific versions and exports.
- Public Arbeitnow listings, manual imports, deduplication, saved jobs, transparent scores and required/preferred skill gaps.
- Resource-backed modules, project evidence, reflective assessment, persistent progress and adaptive unfinished-work scheduling.
- Ten interview categories, project questions, bounded follow-ups, answer feedback and stored history.
- Eight-state application Kanban, notes, dates, timeline, linked resume versions, editable cover letters/email drafts and text exports.
- Account/resume deletion, owner isolation, persistent career memory, checkpoint recovery and failed-workflow retries.
- Non-root Docker images, PostgreSQL/pgvector, Redis request limits, Nginx/CSP, persistent volumes, CI and required documentation/screenshots.

## Active local deployment

Open **http://localhost:8095** and register an account. API documentation: **http://localhost:8095/api/docs**. The deployment uses PostgreSQL and persistent Docker volumes. Generated secrets remain in ignored .env; production sample data is not seeded.

## Known limits
- SQLite is a local development alternative. PostgreSQL is the deployment database.
- Without a configured model, document and interview analysis use labeled deterministic rules.
- Optional sentence embeddings require a locally installed model; otherwise ontology and TF-IDF are labeled.
- No tools can send recruiter emails or submit applications; materials are reviewable drafts and exports.
- Ollama and cached MiniLM embeddings were verified separately on the host. The running Docker default uses local analysis; large optional embedding packages are excluded from the default image. BGE and hosted-provider credentials were not tested.
- Local interview scores measure concept mentions and response structure, not objective correctness; all ratings remain practice indicators.
- Public discovery covers one Arbeitnow feed page, primarily Europe. Availability must be checked at the source when expiry metadata is absent. No unrestricted scraping or authentication bypass is implemented.
- Generic learning topics use clearly labeled roadmap directories; specific official links were verified on 10 December 2026.
- OCR, voice and S3 are optional extensions. Export supports text and original document downloads; rich PDF/DOCX generation is a future enhancement.
- Run one API process/replica. Horizontal scaling requires distributed job claiming. Public hosting requires TLS, secure cookies, backups and deployment-specific review; no cloud service was provisioned.

## Test results
- Backend: 9 passing unit/integration tests; Ruff passing. Includes authentication, parsing, weighted matching, gaps, learning, interview, tracking, account isolation, checkpoint recovery and idempotent retry.
- Frontend: 3 passing tests, successful TypeScript checks and production build. Chart/query code is split into separate bundles.
- Browser: full SQLite journey passed; full PostgreSQL Docker journey passed. Final Docker run passed in 58.6 seconds, including profile/draft refresh persistence, PDF upload, matching, learning evidence, interview completion, themes, mobile layout, separate accounts and deletion of both synthetic accounts through the UI.
- Docker: both images built; PostgreSQL, Redis and backend healthy; frontend served on loopback port 8095.
- Restart: profile, resume analysis, matches, learning, application notes and completed graph history survived backend restart. Synthetic smoke account deleted.
- Live job provider: 100 actual Arbeitnow listings returned with HTTPS source links.
- Ollama: structured output validated using the installed qwen2.5:0.5b model.
- Embeddings: cached all-MiniLM-L6-v2 returned 384-dimensional vectors; semantic similarity verified. Offline mode prevents metadata retries.
- Final health: app API, interactive API docs and OpenAPI schema return HTTP 200. Secrets, dependencies and runtime files are ignored by Git.

## Known bugs

No unresolved failures in verified core workflows. Heuristic parsing and generated material grouping require candidate review. UTC serialization, mobile hero overlap, password-check timing, offline model loading and preferred-skill inference were corrected during verification.

## Next tasks
- No required local verification tasks remain. Docker is running for review at http://localhost:8095.
- Optional extensions and public-hosting requirements are listed under Known limits.
