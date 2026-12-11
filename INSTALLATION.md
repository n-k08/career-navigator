# Installation

## Requirements

- Python 3.10–3.12 supported; Python 3.11+ recommended, Docker uses 3.12. Local verification uses the machine's existing Python 3.10.
- Node 24 (Node 22.12+ is also compatible with the selected Vite version).
- Docker Desktop with Linux containers for PostgreSQL deployment.

## Windows

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
cd frontend
npm.cmd ci
```

Set `.env` as needed. An empty development `SECRET_KEY` creates a persistent random secret in `data/.secret`. Never use this automatic behavior in production. Relative `DATA_DIR` and SQLite database paths resolve from the repository root.

Run the backend and frontend commands in README in separate terminals, or launch hidden background processes:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1
```

The launcher checks ports, writes logs/PIDs to `data/`, and serves `http://127.0.0.1:5173`. Close a foreground process with Ctrl+C. For background processes, inspect `data/processes.json` and stop only the corresponding CareerPilot process tree (Task Manager or `taskkill /PID <verified-pid> /T`). Do not stop unrelated Python or Node processes.

The development environment created during implementation reuses already installed packages with `--system-site-packages`; a clean setup should use the isolated requirements installation above.

## Linux/macOS

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cp .env.example .env
cd frontend && npm ci
```

In separate terminals, run `.venv/bin/python -m uvicorn app.main:app` from `backend` (adjust the relative interpreter path to `../.venv/bin/python`), and `npm run dev` from `frontend`.

## Environment

| Variable | Meaning / default |
|---|---|
| `DATABASE_URL` | SQLite local URL or `postgresql+psycopg://...`; Docker sets PostgreSQL |
| `DATA_DIR` | Private uploads, checkpoints and local database; default repository `data/` |
| `SECRET_KEY` | At least 32 random characters; mandatory in production |
| `POSTGRES_PASSWORD` | Required by Compose; use URL-safe random characters |
| `APP_ENV` | `development` or `production` |
| `COOKIE_SECURE` | `true` with HTTPS; required in production |
| `CORS_ORIGINS` | Comma-separated exact frontend origins |
| `LLM_PROVIDER` | `local`, `ollama`, or a chat-completions-compatible provider name |
| `LLM_MODEL` | Server model identifier; default `qwen2.5:7b` |
| `OLLAMA_URL` | Local Ollama base URL; no API key needed |
| `INFERENCE_URL` | Full compatible `/v1/chat/completions` endpoint for Hugging Face or another provider |
| `INFERENCE_API_KEY` | Optional server-only credential, never sent to React |
| `EMBEDDING_MODEL` | Empty by default; optional `BAAI/bge-small-en-v1.5` |
| `EMBEDDING_DEVICE` | `cpu` by default; optional `cuda` with a compatible runtime |
| `ALLOW_MODEL_DOWNLOAD` | `false` by default; explicit opt-in for embedding downloads |
| `REDIS_URL` | Optional operational Redis connection; Compose provisions Redis |
| `APP_PORT` | Loopback Docker frontend port; default `8095` |
| `TRUST_PROXY` | Enable only behind a trusted proxy that overwrites X-Real-IP; Compose sets it |

## Local models

```sh
ollama pull qwen2.5:7b
```

Set `LLM_PROVIDER=ollama`, then restart the backend. The service needs sufficient RAM for the chosen model. Optional sentence embeddings require `pip install -r backend/requirements-ai.txt`; set the model and opt in to downloading it once. For Docker embeddings, extend the backend image with that optional requirements file and provide a persistent model cache. The default image intentionally excludes large model packages.

Learning resource links were checked against their official sites. Job feeds can be unavailable; paste an employer description to continue. Scanned/image-only PDFs need OCR before upload.
