"""Storage adapter for ResQFlow AI with local JSON fallback."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from models import AIStatusSummary, DashboardResponse, OverviewStats
from sim_data import get_initial_road_segments, get_initial_simulation_state

BASE_DIR = Path(__file__).resolve().parent
LOCAL_DB_PATH = BASE_DIR / "data" / "local_db.json"

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
PLACEHOLDER_KEYS = {"", "your_gemini_api_key_here", "REPLACE_ME"}


def get_storage_mode() -> str:
    """Return active storage mode based on environment configuration."""
    use_local = os.getenv("USE_LOCAL_STORAGE", "true").lower() == "true"
    return "local_json" if use_local else "firestore"


def get_ai_status_summary() -> AIStatusSummary:
    """Check Gemini API configuration safely without exposing the raw key."""
    raw_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    configured = raw_key not in PLACEHOLDER_KEYS

    if configured:
        return AIStatusSummary(
            gemini_configured=True,
            active_mode="LIVE_GEMINI",
            model_name=model_name,
            status_note=f"Gemini API key detected; live {model_name} reasoning available.",
        )

    return AIStatusSummary(
        gemini_configured=False,
        active_mode="RULE_BASED_FALLBACK",
        model_name=model_name,
        status_note=(
            "Running in RULE_BASED_FALLBACK mode (no GEMINI_API_KEY configured). "
            "Add GEMINI_API_KEY to .env anytime to enable live Gemini reasoning."
        ),
    )


def _ensure_stage2_keys(state: dict) -> dict:
    """Upgrade an existing Phase 1 state dict in place if Stage 2A keys are missing."""
    changed = False
    if "road_segments" not in state:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        state["road_segments"] = get_initial_road_segments(now_iso)
        changed = True
    if "action_plans" not in state:
        state["action_plans"] = []
        changed = True
    if "agent_logs" not in state:
        state["agent_logs"] = []
        changed = True

    if changed:
        save_state(state)
    return state


def load_state() -> dict:
    """Load current state from local JSON storage, seeding demo data if missing."""
    if not LOCAL_DB_PATH.exists():
        initial = get_initial_simulation_state()
        save_state(initial)
        return initial

    with LOCAL_DB_PATH.open("r", encoding="utf-8") as f:
        state = json.load(f)
    return _ensure_stage2_keys(state)


def save_state(state: dict) -> None:
    """Persist state cleanly to local JSON storage."""
    LOCAL_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOCAL_DB_PATH.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def reset_state() -> dict:
    """Reset local JSON storage back to the default simulated demo dataset."""
    initial = get_initial_simulation_state()
    save_state(initial)
    return initial


def compute_overview_stats(state: dict) -> OverviewStats:
    """Compute live dashboard KPI metrics from current state lists."""
    disasters = state.get("disasters", [])
    requests = state.get("requests", [])
    resources = state.get("resources", [])
    vehicles = state.get("vehicles", [])
    agents = state.get("agents", [])
    road_segments = state.get("road_segments", [])
    action_plans = state.get("action_plans", [])

    active_disasters = sum(1 for d in disasters if d.get("status") != "CONTAINED")
    critical_disasters = sum(
        1 for d in disasters if d.get("severity") == "CRITICAL" and d.get("status") != "CONTAINED"
    )
    pending_requests = sum(1 for r in requests if r.get("status") == "PENDING")
    p1_requests = sum(
        1 for r in requests if r.get("priority") == "P1" and r.get("status") != "RESOLVED"
    )
    total_people = sum(
        r.get("people_count", 0) for r in requests if r.get("status") != "RESOLVED"
    )
    low_stock_alerts = sum(
        1 for item in resources if item.get("quantity_available", 0) < item.get("min_threshold", 0)
    )
    active_vehicles = sum(1 for v in vehicles if v.get("status") in {"EN_ROUTE", "DELIVERING"})
    pending_approvals = sum(1 for p in action_plans if p.get("status") == "PENDING_APPROVAL")
    blocked_roads = sum(
        1 for r in road_segments if r.get("condition") in {"BLOCKED", "FLOODED"}
    )

    return OverviewStats(
        active_disasters=active_disasters,
        critical_disasters=critical_disasters,
        pending_requests=pending_requests,
        p1_requests=p1_requests,
        total_people_needing_aid=total_people,
        low_stock_alerts=low_stock_alerts,
        active_vehicles=active_vehicles,
        total_vehicles=len(vehicles),
        agents_configured=len(agents),
        pending_approvals=pending_approvals,
        blocked_roads=blocked_roads,
    )


def build_dashboard_response(state: dict) -> DashboardResponse:
    """Build a validated DashboardResponse payload from raw state."""
    return DashboardResponse(
        data_classification=state.get("data_classification", "SIMULATED DEMO DATA"),
        scenario_name=state.get("scenario_name", "Simulated Disaster Scenario"),
        last_updated=state.get("last_updated", ""),
        storage_mode=get_storage_mode(),
        stats=compute_overview_stats(state),
        disasters=state.get("disasters", []),
        requests=state.get("requests", []),
        resources=state.get("resources", []),
        vehicles=state.get("vehicles", []),
        agents=state.get("agents", []),
        road_segments=state.get("road_segments", []),
        action_plans=state.get("action_plans", []),
        agent_logs=state.get("agent_logs", []),
        ai_status=get_ai_status_summary(),
    )
