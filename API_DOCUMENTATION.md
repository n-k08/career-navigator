# API documentation

Interactive OpenAPI documentation: `http://127.0.0.1:8000/api/docs` locally or `http://localhost:8095/api/docs` with Docker. The schema is available at `/api/openapi.json`. Private endpoints require `Authorization: Bearer <access_token>`.

Login and registration accept JSON. Refresh cookies are restricted to `/api/auth`, SameSite strict and HttpOnly. Access-token responses contain `access_token`, `token_type`, and a public user object. Refresh rotates the previous token and rejects replay. Logout revokes the refresh token; an already issued access token remains valid until expiry unless the account is deleted.

| Group | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Authentication | `POST /api/auth/register`, `/login`, `/refresh`, `/logout`; `GET /api/auth/me`; `DELETE /api/auth/me` |
| Profile | `GET, PUT /api/profile`; `POST /api/profile/resume` (upload alias) |
| Resumes | `POST /api/resumes/upload`; `GET /api/resumes`; `GET, DELETE /api/resumes/{id}`; `GET /{id}/file`; `POST /{id}/analyze`, `/{id}/optimize`; `GET /{id}/versions` |
| Jobs | `POST /api/jobs/search`, `/import`; `GET /api/jobs`, `/{id}`; `POST /{id}/match`, `/{id}/save` |
| Skills | `GET /api/skills`, `/api/skill-gaps`; `POST /api/skill-gaps/analyze` |
| Learning | `GET, POST /api/learning/roadmap`; `PUT /api/learning/modules/{id}/progress` |
| Interviews | `POST /api/interviews/start`; `GET /api/interviews/history`, `/{id}`; `POST /{id}/answer`, `/{id}/evaluate` |
| Applications | `GET, POST /api/applications`; `PUT /api/applications/{id}`; `POST /{id}/events` |
| Agents | `POST /api/agents/workflow`; `GET /api/agents/workflow/{id}`, `/api/agents/activity`; `POST /api/agents/workflow/{id}/retry`; `GET /api/agents/workflow/{id}/events` (SSE) |
| Intelligence | `GET /api/dashboard/overview`, `/readiness`, `/recommendations`; `GET /api/memory/search?q=...`; `GET /api/settings` |

Collection APIs expose bounded pagination where applicable: `offset >= 0`, `1 <= limit <= 100`. Stored jobs accept `q`, `saved`, and maximum required `experience`. Provider search returns up to one public feed page, filtered locally.

## Examples

```json
POST /api/jobs/import
{
  "title": "Backend Developer",
  "company": "Employer from the original listing",
  "location": "Remote",
  "description": "Paste the complete employer description here.",
  "required_skills": ["Python", "SQL"],
  "preferred_skills": ["Docker"],
  "min_experience": 2,
  "url": "https://example.com/original-listing"
}
```

This is a schema example, not an inserted listing. Import returns the owned job ID and a workflow ID. Poll that workflow or use its authenticated SSE stream. SSE clients must use fetch with an Authorization header, rather than an unauthenticated EventSource URL.

```json
PUT /api/learning/modules/{id}/progress
{
  "completed": true,
  "evidence": "A project URL or detailed practical implementation notes.",
  "quiz_answer": "A reflection of at least twelve words about the use case, tradeoffs and tests."
}
```

Completion adds self-reported partial evidence, never independent certification.

Errors use `{"error":{"code":422,"message":"..."}}`; no password, token, raw exception or resume content is included. Validation errors return 422, missing/foreign-owned entities 404, expired auth 401, duplicate registration 409, rate limits 429, provider outages 503.
