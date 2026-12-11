# Database schema

All entities have UUID string primary keys, creation timestamps and update timestamps. Owned entities have an indexed `user_id` referencing `users.id ON DELETE CASCADE`. SQLite enables foreign keys and WAL; PostgreSQL is the deployment source of truth.

| Area | Tables | Key relationships / constraints |
|---|---|---|
| Identity | users, refresh_tokens | Unique email, unique refresh-token hash, expiry |
| Profile | candidate_profiles, career_preferences, target_roles | One profile and preferences row per user; configurable score weights |
| Documents | resumes, resume_versions | Original stored outside DB; versions cascade with resume, optional job reference |
| Skills | skills, candidate_skills | Unique skill name, unique owner/skill; evidence JSON and explicit evidence status |
| Jobs | companies, jobs, job_skills, job_matches | Unique owner/fingerprint for deduplication; unique job/skill, owner/job match |
| Analysis | skill_gaps | Unique owner/job/skill; priority, status and project recommendation |
| Learning | learning_roadmaps, learning_modules, learning_progress | Module references roadmap and skill; unique owner/module progress |
| Interviews | interview_sessions, interview_questions, interview_answers, interview_feedback | Ordered questions; unique owner/question answer; unique owner/answer feedback |
| Applications | applications, application_events | Unique owner/job; optional resume version; dated timeline |
| Orchestration | agent_runs, career_memory, notifications | Indexed recovery status/date, persisted payload and state; owner-scoped memory |

JSON fields store bounded structured evidence, resource lists, evaluations and agent state. They do not replace entity relationships. Documents are plain extracted text in SQL plus original bytes in private file storage.

## Migrations

`0001` creates the initial normalized SQLAlchemy metadata baseline. Treat it as immutable once deployed; all future schema changes require separate Alembic revisions. `0002` enables PostgreSQL pgvector and adds a 384-dimensional `vector_embedding` column and HNSW cosine index. The portable `embedding` JSON column remains available in local mode.

When configured, BGE-small sentence embeddings populate both memory representations. The PostgreSQL retrieval query filters on `user_id` before selecting the five closest vectors. No cross-user semantic search is exposed.

```sh
cd backend
alembic upgrade head
alembic current
```

API startup applies pending migrations before accepting traffic. Use a single migration job before scaling deployment processes. Back up PostgreSQL and uploaded files together. Refresh-token hashes and local signing secrets must not be logged or committed.
