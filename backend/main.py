"""ResQFlow AI - FastAPI Application (Phase 2: Agents + HITL Endpoints)."""

from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from agents.emergency_request import triage_new_sos_request
from agents.orchestrator import run_coordination_cycle
from hitl import (
    PlanConflictError,
    PlanNotFoundError,
    PlanValidationError,
    apply_plan_decision,
)
from models import (
    AgentLogEntry,
    CoordinationRunResponse,
    CreateSOSRequest,
    DashboardResponse,
    PlanDecisionRequest,
    RoadConditionUpdate,
)
from storage import (
    build_dashboard_response,
    get_storage_mode,
    load_state,
    reset_state,
    save_state,
)

load_dotenv()

app = FastAPI(
    title="ResQFlow AI API",
    description="Disaster response and relief coordination platform with 5 cooperating agents and human-in-the-loop approval.",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    """Health check endpoint to verify the backend is running."""
    return {
        "status": "ok",
        "service": "ResQFlow AI Backend",
        "phase": "2",
        "storage_mode": get_storage_mode(),
    }


@app.get("/api/dashboard", response_model=DashboardResponse)
def get_dashboard():
    """Return the current simulated command center state."""
    state = load_state()
    return build_dashboard_response(state)


@app.post("/api/simulation/reset", response_model=DashboardResponse)
def reset_simulation():
    """Reset the simulated demo dataset to its initial state."""
    state = reset_state()
    return build_dashboard_response(state)


@app.post("/api/coordination/run", response_model=CoordinationRunResponse)
def run_coordination():
    """
    Run all 5 cooperating agents via the orchestrator and save a new ActionPlan
    strictly in PENDING_APPROVAL status along with explainable agent_logs.
    """
    state = load_state()
    updated_state, action_plan = run_coordination_cycle(state)
    save_state(updated_state)
    return CoordinationRunResponse(
        plan=action_plan,
        dashboard=build_dashboard_response(updated_state),
    )


@app.post("/api/plans/{plan_id}/decision", response_model=DashboardResponse)
def submit_plan_decision(plan_id: str, payload: PlanDecisionRequest):
    """Apply a human operator's APPROVED, MODIFIED, or REJECTED decision."""
    state = load_state()
    try:
        updated_state = apply_plan_decision(state, plan_id, payload)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PlanConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PlanValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_state(updated_state)
    return build_dashboard_response(updated_state)


@app.post("/api/requests", response_model=DashboardResponse)
def create_simulated_sos_request(payload: CreateSOSRequest):
    """
    Accept a new simulated SOS message, triage it with Agent 2, and save it as PENDING
    without triggering any real-world emergency dispatch.
    """
    state = load_state()
    requests = state.setdefault("requests", [])

    existing_nums = []
    for req in requests:
        rid = str(req.get("id", ""))
        if rid.startswith("SOS-") and rid[4:].isdigit():
            existing_nums.append(int(rid[4:]))
    next_num = max(existing_nums, default=100) + 1
    new_id = f"SOS-{next_num}"

    new_req, mode = triage_new_sos_request(
        request_id=new_id,
        caller_name=payload.caller_name,
        location_name=payload.location_name,
        people_count=payload.people_count,
        raw_message=payload.raw_message,
        lat=payload.lat,
        lng=payload.lng,
    )
    requests.insert(0, new_req.model_dump())

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cycle_id = f"SOS-TRIAGE-{new_id}"
    state.setdefault("agent_logs", []).append(
        AgentLogEntry(
            id=f"LOG-{cycle_id}-A2",
            cycle_id=cycle_id,
            agent_order=2,
            agent_name="Emergency Request Agent",
            execution_mode=mode,
            input_summary=f"New simulated SOS from {payload.caller_name} at {payload.location_name}",
            decision_summary=(
                f"Triaged {new_id} as {new_req.priority} ({new_req.category}) for "
                f"{new_req.people_count} people; saved as PENDING."
            ),
            reasoning_points=[
                "Evaluated incoming simulated SOS text without executing dispatch.",
                f"Assigned category={new_req.category}, priority={new_req.priority}.",
            ],
            handoff_target="Pending SOS Queue (Run coordination to plan relief)",
            latency_ms=1,
            timestamp=now_iso,
            is_simulated=True,
        ).model_dump()
    )
    state["last_updated"] = now_iso
    save_state(state)
    return build_dashboard_response(state)


@app.patch("/api/roads/{road_id}", response_model=DashboardResponse)
def update_simulated_road_condition(road_id: str, payload: RoadConditionUpdate):
    """Update a simulated road segment condition for subsequent Dijkstra route planning."""
    state = load_state()
    road_segments = state.get("road_segments", [])
    target = next((r for r in road_segments if r.get("id") == road_id), None)

    if target is None:
        raise HTTPException(
            status_code=404,
            detail=f"Simulated road segment '{road_id}' was not found.",
        )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_condition = target.get("condition", "UNKNOWN")
    target["condition"] = payload.condition
    target["data_source"] = "OPERATOR_UPDATED"
    target["verified_by_human"] = payload.verified_by_human
    target["updated_at"] = now_iso

    if payload.hazard_note is not None and payload.hazard_note.strip():
        note = payload.hazard_note.strip()
        target["hazard_note"] = (
            note if "[SIMULATED" in note.upper() else f"[SIMULATED - OPERATOR] {note}"
        )
    else:
        target["hazard_note"] = (
            f"[SIMULATED - OPERATOR] Condition updated from {old_condition} to {payload.condition}."
        )

    state.setdefault("agent_logs", []).append(
        AgentLogEntry(
            id=f"LOG-ROAD-{road_id}-{len(state.get('agent_logs', [])) + 1}",
            cycle_id=f"ROAD-UPDATE-{road_id}",
            agent_order=0,
            agent_name="Human Operator",
            execution_mode="OPERATOR_DECISION",
            input_summary=f"Road {road_id} ({target['name']})",
            decision_summary=(
                f"Updated simulated condition from {old_condition} to {payload.condition}."
            ),
            reasoning_points=[
                target["hazard_note"],
                "Subsequent Route Planning Agent runs will use this updated road condition.",
            ],
            handoff_target="Route Planning Agent",
            latency_ms=0,
            timestamp=now_iso,
            is_simulated=True,
        ).model_dump()
    )
    state["last_updated"] = now_iso
    save_state(state)
    return build_dashboard_response(state)
