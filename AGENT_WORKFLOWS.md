# Agent workflows

The graph uses a typed `CareerState`: owner UUID, run UUID, trigger, validated payload, execution plan, completed nodes and results. The browser chooses an allowed trigger, never an arbitrary node or instruction. Entity ownership is checked before queueing and again inside each node.

| Trigger | Execution plan | Outputs |
|---|---|---|
| Resume uploaded / reanalyzed | Resume → skill gap → learning | Source-backed profile, document checks, rematched jobs, roadmap |
| Job imported | Discovery → skill gap → learning | Deduplicated real listing, requirements, explained match and gaps, roadmap |
| Profile updated | Skill gap → learning | Recomputed job compatibility and priorities |
| Learning updated | Skill gap → learning | Evidence credit and updated priorities; completed work retained |
| Interview completed | Interview → learning | Saved evaluation, preparation notification, current roadmap |
| Application prepared | Application | Editable evidence-backed cover letter and email drafts, human-review marker |

The job provider adapter runs from the discovery API before a user chooses a listing to import. No unrestricted website browsing or authenticated scraping is available to an agent. Manual import always works independently of external providers.

## Durability

1. An API mutation commits an `agent_runs` record before dispatching a bounded background task.
2. LangGraph checkpoints every graph transition to disk or PostgreSQL.
3. Each node commits career changes, memory, its result and completion event in one transaction.
4. If a crash occurs after the database commit but before the graph checkpoint, the node recognizes its saved result and avoids repeating side effects.
5. Startup recovers queued/running tasks. A completed run is a no-op on replay; failed runs can be retried through the UI/API.

Transient database/time-out errors receive two bounded attempts. Graph recursion is capped at twelve. Model requests receive two attempts, bounded input/output and a timeout, then return to deterministic analysis. Agent failures are visible with safe messages and do not become silent success.

## Shared memory and human control

Resume excerpts, job text, roadmap summaries, interview feedback, application preparation and node results are saved to owner-scoped career memory. Optional BGE-small embeddings enable PostgreSQL vector retrieval. Important facts never depend on conversation history.

Application drafts carry `approval: human_review_required` and `sent: false`. There is no sending or submission tool to bypass that boundary. Users edit/export materials and record externally performed application events themselves. Adding a tool that contacts anyone requires a separate authenticated approval record and idempotent delivery design.
