import time

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AgentRun
from app.workflows import checkpointer, graph, recover_workflows


def wait_for_run(client, headers, run_id):
    for _ in range(400):
        response = client.get("/api/agents/workflow/" + run_id, headers=headers)
        if response.status_code == 429:
            # Polling at normal UI cadence avoids exhausting the limiter.
            raise AssertionError("Test unexpectedly exceeded request budget")
        run = response.json()
        if run["status"] in ["completed", "failed"]:
            assert run["status"] == "completed", run
            return run
        time.sleep(0.1)
    raise AssertionError("Recovery did not complete")


def test_startup_recovers_durable_queued_run(client, account):
    with SessionLocal() as db:
        run = AgentRun(
            user_id=account["user"]["id"],
            trigger="profile_updated",
            status="queued",
            payload={},
            state={},
            events=[],
        )
        db.add(run)
        db.commit()
        run_id = run.id
    recover_workflows()
    result = wait_for_run(client, account["headers"], run_id)
    assert [e["agent"] for e in result["events"]] == ["skill_gap", "learning"]
    with checkpointer() as saver:
        snapshot = graph(saver).get_state(
            {"configurable": {"thread_id": account["user"]["id"] + ":" + run_id}}
        )
        assert snapshot.values["user_id"] == account["user"]["id"]
        assert snapshot.values["done"] == ["skill_gap", "learning"]
        assert not snapshot.next


def test_failed_run_retry_preserves_completed_node_side_effects(client, account):
    uid = account["user"]["id"]
    with SessionLocal() as db:
        run = AgentRun(
            user_id=uid,
            trigger="profile_updated",
            status="failed",
            payload={},
            events=[
                {
                    "agent": "skill_gap",
                    "status": "completed",
                    "time": "2026-12-10T12:00:00Z",
                    "summary": {"jobs_analyzed": 0},
                }
            ],
            state={"results": {"skill_gap": {"jobs_analyzed": 0}}},
            error="Temporary interruption",
        )
        db.add(run)
        db.commit()
        run_id = run.id
    response = client.post("/api/agents/workflow/" + run_id + "/retry", headers=account["headers"])
    assert response.status_code == 200
    run = wait_for_run(client, account["headers"], run_id)
    assert [e["agent"] for e in run["events"]] == ["skill_gap", "learning"]
    assert run["error"] is None
    assert (
        client.post("/api/agents/workflow/" + run_id + "/retry", headers=account["headers"]).status_code
        == 409
    )
    with SessionLocal() as db:
        assert db.scalar(select(AgentRun).where(AgentRun.id == run_id)).state["done"] == [
            "skill_gap",
            "learning",
        ]
