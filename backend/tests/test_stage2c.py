"""Comprehensive unit tests for Stage 2C: Agents 3, 4, 5, and Orchestrator."""

import json
import sys
from copy import deepcopy
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.disaster_monitor import run_disaster_monitoring_agent  # noqa: E402
from agents.emergency_request import run_emergency_request_agent  # noqa: E402
from agents.orchestrator import run_coordination_cycle  # noqa: E402
from agents.resource_manager import run_resource_management_agent  # noqa: E402
from agents.route_planner import (  # noqa: E402
    find_shortest_eligible_route,
    run_route_planning_agent,
)
from sim_data import get_initial_simulation_state  # noqa: E402


def test_agent3_non_binding_and_insufficient_stock(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = get_initial_simulation_state()
    original_resources = deepcopy(state["resources"])

    # Shrink medical kits to force an insufficient-stock partial allocation
    for item in state["resources"]:
        if item["id"] == "RES-003":
            item["quantity_available"] = 3
        if item["id"] == "RES-006":
            item["quantity_available"] = 0

    d_rep, _ = run_disaster_monitoring_agent(
        disasters=state["disasters"],
        road_segments=state["road_segments"],
        cycle_id="CYC-RES",
    )
    sos_batch, _ = run_emergency_request_agent(
        requests=state["requests"],
        disaster_report=d_rep,
        cycle_id="CYC-RES",
    )
    res_rep, log3 = run_resource_management_agent(
        prioritized_batch=sos_batch,
        resources=state["resources"],
        vehicles=state["vehicles"],
        cycle_id="CYC-RES",
    )

    # Stock must remain untouched (non-binding)
    assert res_rep.is_binding is False
    assert state["resources"][0]["quantity_available"] == original_resources[0]["quantity_available"]
    assert any(a.fulfillment_status == "PARTIAL" and a.recommended_quantity == 3 for a in res_rep.allocations)
    assert any("INSUFFICIENT STOCK" in w for w in res_rep.shortage_warnings)
    assert log3.handoff_target == "Route Planning Agent"


def test_agent4_dijkstra_excludes_flooded_and_blocked_roads():
    state = get_initial_simulation_state()
    roads = state["road_segments"]

    # Westside Medical Cache -> River East Primary School Rooftop must detour around RD-08 (FLOODED)
    path = find_shortest_eligible_route(
        "Westside Medical Cache", "River East Primary School Rooftop", roads
    )
    assert path["reachable"] is True
    assert "RD-08" not in path["segment_ids"]
    assert "RD-09" not in path["segment_ids"]
    assert path["segment_ids"] == ["RD-15", "RD-07"]
    assert path["distance_km"] == 7.2
    assert path["cost_minutes"] == 17


def test_agent4_handles_road_cut_off_gracefully(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = get_initial_simulation_state()

    # Force SOS-102 (Harbor Dockyard Shelter B) to PENDING so it enters the pipeline
    for req in state["requests"]:
        if req["id"] == "SOS-102":
            req["status"] = "PENDING"

    d_rep, _ = run_disaster_monitoring_agent(
        disasters=state["disasters"],
        road_segments=state["road_segments"],
        cycle_id="CYC-CUTOFF",
    )
    sos_batch, _ = run_emergency_request_agent(
        requests=state["requests"],
        disaster_report=d_rep,
        cycle_id="CYC-CUTOFF",
    )
    res_rep, _ = run_resource_management_agent(
        prioritized_batch=sos_batch,
        resources=state["resources"],
        vehicles=state["vehicles"],
        cycle_id="CYC-CUTOFF",
    )
    route_rep, log4 = run_route_planning_agent(
        resource_report=res_rep,
        disaster_report=d_rep,
        road_segments=state["road_segments"],
        cycle_id="CYC-CUTOFF",
    )

    assert "SOS-102" in route_rep.cut_off_requests
    cutoff_eval = next(e for e in route_rep.evaluations if e.request_id == "SOS-102")
    assert cutoff_eval.route_status == "ROAD_CUT_OFF"
    assert cutoff_eval.road_segment_ids == []
    assert "SIMULATED" in cutoff_eval.route_summary
    assert "UNVERIFIED" in cutoff_eval.route_summary
    assert cutoff_eval.verified_by_human is False
    assert "not verified as physically safe" in cutoff_eval.safety_notice.lower()
    assert log4.handoff_target == "Central Coordination Agent"


def test_orchestrator_runs_all_5_agents_and_keeps_pending_approval(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    initial = get_initial_simulation_state()

    updated_state, plan = run_coordination_cycle(initial)

    # Plan MUST stay in PENDING_APPROVAL and never mutate stock/vehicles/requests
    assert plan.status == "PENDING_APPROVAL"
    assert plan.execution_mode == "RULE_BASED_FALLBACK"
    assert plan.is_simulated is True
    assert "does not perform real-world" in plan.safety_disclaimer.lower()
    assert len(plan.proposed_dispatches) == 4
    assert updated_state["resources"] == initial["resources"]
    assert updated_state["requests"] == initial["requests"]
    assert updated_state["vehicles"] == initial["vehicles"]

    # Every dispatch is clearly labeled simulated & unverified
    for disp in plan.proposed_dispatches:
        assert "SIMULATED" in disp.route_summary
        assert "UNVERIFIED" in disp.route_summary
        assert disp.data_provenance == "SIMULATED_UNVERIFIED_ROAD_NETWORK"

    # Activity log captures all 5 cooperating agents + handoff chain
    assert len(updated_state["agent_logs"]) == 5
    orders = [entry["agent_order"] for entry in updated_state["agent_logs"]]
    assert orders == [1, 2, 3, 4, 5]
    handoffs = [entry["handoff_target"] for entry in updated_state["agent_logs"]]
    assert handoffs == [
        "Emergency Request Agent",
        "Resource Management Agent",
        "Route Planning Agent",
        "Central Coordination Agent",
        "Human Operator (Approval Gate)",
    ]
    assert updated_state["agents"][4]["status"] == "WAITING_APPROVAL"


def test_orchestrator_handles_empty_pending_requests_and_live_gemini_mock(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaMockedTestKey12345678")
    state = get_initial_simulation_state()
    for req in state["requests"]:
        req["status"] = "RESOLVED"

    # Mock raw_caller returning valid JSON matching whichever schema is passed
    def _schema_aware_mock(prompt, system_instruction, response_schema, model_name, api_key):
        name = response_schema.__name__
        if name == "DisasterMonitorAIOutput":
            return json.dumps(
                {
                    "overall_threat_level": "HIGH",
                    "affected_zones": ["River East District"],
                    "critical_zones": ["River East District"],
                    "zone_assessments": [],
                    "situation_brief": "[SIMULATED] Mock Gemini brief.",
                    "reasoning_points": ["Mocked Gemini Agent 1 reasoning."],
                }
            )
        if name == "EmergencyBatchAIOutput":
            return json.dumps(
                {
                    "prioritized_requests": [],
                    "triage_summary": "[SIMULATED] Zero pending requests.",
                    "reasoning_points": ["No pending SOS items."],
                }
            )
        if name == "ResourceAdvisorAIOutput":
            return json.dumps(
                {
                    "summary": "[SIMULATED] No allocations needed.",
                    "reasoning_points": ["Queue empty."],
                    "conservation_notes": ["Maintain reserves."],
                }
            )
        if name == "RouteAdvisorAIOutput":
            return json.dumps(
                {
                    "summary": "[SIMULATED & UNVERIFIED] No routes requested.",
                    "reasoning_points": ["Zero legs evaluated."],
                }
            )
        return json.dumps(
            {
                "summary": "[SIMULATED PROPOSAL] No active dispatches needed; pending review.",
                "rationale": "All simulated SOS items are currently resolved.",
                "conflict_resolutions": ["None."],
                "confidence_score": 0.9,
                "reasoning_points": ["Mocked Gemini Agent 5 synthesis."],
            }
        )

    updated_state, plan = run_coordination_cycle(state, raw_caller=_schema_aware_mock)
    assert plan.status == "PENDING_APPROVAL"
    assert plan.execution_mode == "LIVE_GEMINI"
    assert plan.proposed_dispatches == []
    assert len(updated_state["agent_logs"]) == 5
    assert all(log["execution_mode"] == "LIVE_GEMINI" for log in updated_state["agent_logs"])
