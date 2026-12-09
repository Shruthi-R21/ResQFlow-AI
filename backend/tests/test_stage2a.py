"""Unit tests for Stage 2A: models, road graph seeding, and storage migration."""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
import storage  # noqa: E402
from models import ActionPlan, AgentLogEntry  # noqa: E402


def test_stage2a_road_network_seeded_and_classified_simulated(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    dashboard = main.get_dashboard()

    assert len(dashboard.road_segments) == 15
    assert all(seg.is_simulated is True for seg in dashboard.road_segments)
    assert all(seg.verified_by_human is False for seg in dashboard.road_segments)
    assert dashboard.stats.blocked_roads == 3
    assert dashboard.stats.pending_approvals == 0
    assert dashboard.action_plans == []
    assert dashboard.agent_logs == []
    assert dashboard.ai_status is not None
    assert dashboard.ai_status.gemini_configured is False
    assert dashboard.ai_status.active_mode == "RULE_BASED_FALLBACK"


def test_stage2a_upgrades_phase1_local_db_without_losing_data(tmp_path, monkeypatch):
    legacy_path = tmp_path / "local_db.json"
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", legacy_path)

    legacy_state = {
        "data_classification": "SIMULATED DEMO DATA",
        "scenario_name": "Custom Phase 1 Snapshot",
        "last_updated": "2026-12-09T00:00:00Z",
        "disasters": [],
        "requests": [],
        "resources": [],
        "vehicles": [],
        "agents": [],
    }
    legacy_path.write_text(json.dumps(legacy_state), encoding="utf-8")

    loaded = storage.load_state()
    assert loaded["scenario_name"] == "Custom Phase 1 Snapshot"
    assert len(loaded["road_segments"]) == 15
    assert loaded["action_plans"] == []
    assert loaded["agent_logs"] == []


def test_stage2a_action_plan_defaults_to_pending_human_approval():
    plan = ActionPlan(
        id="PLAN-001",
        cycle_id="CYC-001",
        summary="Simulated test plan",
        rationale="Testing HITL default status",
        confidence_score=0.85,
        created_at="2026-12-09T07:00:00Z",
    )
    assert plan.status == "PENDING_APPROVAL"
    assert plan.is_simulated is True
    assert "does not perform real-world emergency dispatch" in plan.safety_disclaimer.lower()

    log = AgentLogEntry(
        id="LOG-001",
        cycle_id="CYC-001",
        agent_order=1,
        agent_name="Disaster Monitoring Agent",
        execution_mode="RULE_BASED_FALLBACK",
        input_summary="4 simulated disasters",
        decision_summary="1 critical flood zone flagged",
        handoff_target="Emergency Request Agent",
        latency_ms=12,
        timestamp="2026-12-09T07:00:00Z",
    )
    assert log.is_simulated is True
