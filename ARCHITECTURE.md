# Architecture

## Assessment and boundaries

The upstream repository had no commits or application files. This implementation establishes an API-first monorepo. Business rules live in backend services, inference in its own provider module, and orchestration in LangGraph. React handles interaction and presentation, with shared API helpers and server-state caching.

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI / JWT authorization]
  API --> SQL[(PostgreSQL source of truth)]
  API --> Files[Private upload storage]
  API --> Runs[Persisted workflow queue]
  Runs --> Graph[Conditional LangGraph]
  Graph --> Resume[Resume intelligence]
  Graph --> Discovery[Job discovery]
  Graph --> Gaps[Skill gap analysis]
  Graph --> Learning[Personalized learning]
  Graph --> Interview[Interview preparation]
  Graph --> Application[Application materials]
  Graph --> SQL
  Graph --> Checkpoints[(Durable checkpoints)]
  SQL --> Vector[pgvector memory retrieval]
  Resume --> LLM[Optional bounded inference]
  Interview --> LLM
```

## Repository

```
backend/app/       configuration, models, auth, API, services, matching, providers, inference, workflows
backend/migrations/ Alembic revisions (portable baseline, PostgreSQL vector extension)
backend/tests/     authentication, parsing, isolation, matching and connected workflow tests
frontend/src/      typed API client, reusable UI primitives, ten workspace views
frontend/e2e/      browser candidate journey and screenshots
scripts/           Windows local launcher
docs/screenshots/ browser evidence
.github/workflows/ CI
```

## Persistence and isolation

Every user-owned table carries an indexed owner ID. API lookups check both entity and owner. Join paths begin from owned rows. Foreign keys cascade deletion from the user. Shared skills and employer names contain no private candidate information.

The database owns career facts, progress and run status. LangGraph checkpoints use a separate local SQLite file, or the same PostgreSQL database in Docker. A run's thread ID includes the owner UUID and run UUID. Checkpoint state is never accepted from the browser.

The bounded thread pool executes long workflows outside request handling. Each agent commits its side effects with an idempotency marker and run event. Startup recovers queued or running records. Failed runs require explicit retry. The local launcher and Compose run a single API process; horizontal worker scaling needs a distributed queue/claiming mechanism before increasing replicas.

## Security

Passwords use salted scrypt. Access JWTs expire in 30 minutes; refresh tokens are random, hashed in the database, rotated, and stored in strict SameSite HttpOnly cookies. Browser access tokens live in memory. API authorization runs on every private route. Development cookies permit HTTP on loopback; production requires secure cookies and an explicit secret.

Resume extension and content signatures are checked. Uploads are capped at 10 MB; PDFs at 100 pages; DOCX expansion at 30 MB. Generated storage names discard original paths. Scanned PDFs must be OCRed separately. Job URLs are reference links and are not fetched. The public job adapter only accesses a hardcoded API endpoint, preventing user-controlled internal URL fetching.

Documents are untrusted data. The optional LLM has no tools, accepts bounded input and returns validated schemas. Extracted resume facts must have exact source excerpts. No model output can invoke APIs or change authentication or workflow routing.

## External dependencies and fallbacks

The public Arbeitnow adapter is independent of manual import; provider failure returns a clear 503 without affecting manual workflows. No mandatory paid AI dependency exists. Optional embeddings never silently become verified skill evidence. The semantic comparison records its method.

Redis supplies shared request limits in Compose, with a bounded in-process fallback if unavailable. Career facts and workflow recovery never depend on volatile cache state. The private proxy overwrites client IP headers; do not enable trusted-proxy mode on an exposed backend.

## Library references

Implementation uses [FastAPI's JWT guidance](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) and [LangGraph SQLite persistence](https://reference.langchain.com/python/langgraph.checkpoint.sqlite). Public listings use [Arbeitnow's documented API](https://www.arbeitnow.com/blog/job-board-api). Learning links are documented in `services.RESOURCES` with their verification date.
