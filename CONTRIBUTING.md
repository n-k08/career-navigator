# Contributing

Start with README, ARCHITECTURE and DEVELOPMENT_STATUS. Keep the application running after each feature change.

- Place business rules in backend services, inference in `llm.py`, provider integration in independent adapters, and routing/checkpointing in `workflows.py`.
- Add a typed Pydantic schema for any new mutation. Query user-owned entities with both owner and ID. Never accept a client-supplied owner ID.
- Create a new Alembic revision for schema changes; do not edit deployed migration history. Update the TypeScript DTOs and OpenAPI documentation.
- Keep score calculations deterministic and explained. Preserve source evidence. Do not turn resume claims into certified skills or fabricate career facts.
- Treat job descriptions and uploaded documents as untrusted data. Adding external tools needs explicit authorization checks, bounded execution and idempotency.
- Never add application submission, recruiter contact or outbound email without an auditable human approval flow.
- Add meaningful tests for changed behavior and run the relevant suite. Exercise end-to-end persistence and a second user for owner-scoped data changes.
- Do not commit `.env`, uploads, model caches, tokens, real resumes, database files or private screenshots.

Submit a focused change describing the user-visible behavior, validation performed and material limitations. Frontend components should have accessible names, loading/error states, keyboard controls and responsive layouts.
