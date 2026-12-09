"""Unit tests for Phase 1 simulated dashboard backend."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
import storage  # noqa: E402


def test_health_endpoint_preserved():
    result = main.health_check()
    assert result["status"] == "ok"
    assert result["service"] == "ResQFlow AI Backend"
    assert result["storage_mode"] in {"local_json", "firestore"}


def test_dashboard_returns_simulated_demo_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")

    dashboard = main.get_dashboard()

    assert dashboard.data_classification == "SIMULATED DEMO DATA"
    assert len(dashboard.disasters) == 4
    assert len(dashboard.requests) == 6
    assert len(dashboard.resources) == 6
    assert len(dashboard.vehicles) == 5
    assert len(dashboard.agents) == 5

    # Ensure all 5 agents remain simulated status indicators in Phase 1
    assert all(agent.is_ai_active is False for agent in dashboard.agents)

    # Ensure computed KPI counts match simulated records
    assert dashboard.stats.active_disasters == 4
    assert dashboard.stats.critical_disasters == 1
    assert dashboard.stats.pending_requests == 4
    assert dashboard.stats.p1_requests == 2
    assert dashboard.stats.low_stock_alerts == 2
    assert dashboard.stats.active_vehicles == 4


def test_simulation_reset_recreates_clean_state(tmp_path, monkeypatch):
    test_db = tmp_path / "local_db.json"
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", test_db)

    state = storage.load_state()
    state["disasters"] = []
    storage.save_state(state)
    assert len(main.get_dashboard().disasters) == 0

    reset_dashboard = main.reset_simulation()
    assert len(reset_dashboard.disasters) == 4
    assert test_db.exists()
