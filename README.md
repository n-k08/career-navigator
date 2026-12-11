# CareerPilot AI

**Your Autonomous AI Career Strategist.** A persistent career workspace connecting resume evidence, opportunities, skill gaps, learning, interview practice, and application preparation.

React / TypeScript / Vite / Tailwind / shadcn-style primitives / TanStack Query / Recharts. FastAPI / SQLAlchemy / Alembic / LangGraph. PostgreSQL + pgvector deployment, with SQLite for lightweight local development.

## Start locally

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm.cmd ci
```

Run from the repository root in two terminals:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. Register a personal account. No sample qualifications or job listings are inserted. See [INSTALLATION.md](INSTALLATION.md) for Linux, configuration and a Windows background launcher.

## Docker

Copy `.env.example` to `.env`. Set a random `SECRET_KEY` of at least 32 characters and `POSTGRES_PASSWORD` (use URL-safe characters). Then:

```sh
docker compose up --build -d
```

Open **http://localhost:8095**. The PostgreSQL database and uploads use named volumes. See [DEPLOYMENT.md](DEPLOYMENT.md) before exposing the app publicly.

## A real candidate workflow

1. Define your target roles, locations, skills and weekly learning hours.
2. Upload a text-based PDF or DOCX. Check the extracted profile and document review.
3. Paste an actual job description or search the Arbeitnow public feed (primarily Europe).
4. Inspect the compatibility components, evidence, missing skills and matching-method comparison.
5. Work through generated learning modules. Add project evidence and a reflection to record completion.
6. Practice a role-specific text interview and review saved feedback.
7. Add an opportunity to the application tracker. Edit drafts, export text, update status and keep timeline notes.

Agents route only the relevant work through a LangGraph state machine. Every run has persisted events, node results and checkpoints. Queued/interrupted runs are recovered at startup. Dashboard values come from the authenticated user's database records.

## Honest analysis modes

- **Local default:** bounded document parsing, skill ontology, TF-IDF text similarity, transparent matching rules, curated interview questions and a clearly labeled keyword-based practice rubric.
- **Model assisted:** configure Ollama or a Hugging Face/OpenAI-compatible chat-completions endpoint. Structured outputs are validated. Resume list entries must be exact excerpts from the uploaded text. Failed inference falls back to local rules.
- **Sentence embeddings:** install `backend/requirements-ai.txt` and set `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`. Model downloads are opt-in. With 384-dimensional embeddings, PostgreSQL memory retrieval uses pgvector; local retrieval uses text similarity.

Skills listed in a resume are claims, not proof of mastery. Practical self-reported excerpts and learning evidence receive partial credit. Compatibility and readiness are preparation indicators, never hiring probabilities. Interview ratings are subjective. The local rubric cannot establish technical correctness.

There are no tools for sending emails, contacting recruiters, or submitting applications. Generated materials are editable drafts, exported only by the user.

## Documentation

- [Architecture](ARCHITECTURE.md), [database schema](DATABASE_SCHEMA.md), [API](API_DOCUMENTATION.md)
- [Agent workflows](AGENT_WORKFLOWS.md), [installation](INSTALLATION.md), [deployment](DEPLOYMENT.md)
- [Testing](TESTING.md), [contributing](CONTRIBUTING.md), [development status](DEVELOPMENT_STATUS.md)

![CareerPilot welcome screen](docs/screenshots/welcome.png)
![CareerPilot workspace — synthetic browser-test account](docs/screenshots/workspace.png)

Screenshots are captured by the browser test using explicitly synthetic accounts, not seeded production data.
