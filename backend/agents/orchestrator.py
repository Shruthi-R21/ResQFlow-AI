"""Orchestrator coordinating all 5 cooperating agents and logging their handoffs."""

from copy import deepcopy
from datetime import datetime, timezone
from typing import Callable, Optional

from agents.central_coordinator import run_central_coordination_agent
from agents.disaster_monitor import run_disaster_monitoring_agent
from agents.emergency_request import run_emergency_request_agent
from agents.resource_manager import run_resource_management_agent
from agents.route_planner import run_route_planning_agent
from models import ActionPlan


def run_coordination_cycle(
    state: dict,
    *,
    raw_caller: Optional[Callable] = None,
) -> tuple[dict, ActionPlan]:
    """
    Execute Agents 1 -> 2 -> 3 -> 4 -> 5 in sequence against simulated state.

    Important safety invariant:
    - Never modifies resources, emergency_requests, or vehicles directly.
    - Always stores the generated ActionPlan with status='PENDING_APPROVAL'.
    """
    next_state = deepcopy(state)
    existing_plans = next_state.setdefault("action_plans", [])
    existing_logs = next_state.setdefault("agent_logs", [])

    cycle_num = len(existing_plans) + 1
    cycle_id = f"CYC-{cycle_num:03d}"
    plan_id = f"PLAN-{cycle_num:03d}"

    disasters = next_state.get("disasters", [])
    requests = next_state.get("requests", [])
    resources = next_state.get("resources", [])
    vehicles = next_state.get("vehicles", [])
    road_segments = next_state.get("road_segments", [])

    # Step 1: Disaster Monitoring Agent
    disaster_report, log_1 = run_disaster_monitoring_agent(
        disasters=disasters,
        road_segments=road_segments,
        cycle_id=cycle_id,
        raw_caller=raw_caller,
    )

    # Step 2: Emergency Request Agent (consumes Agent 1 report)
    sos_batch, log_2 = run_emergency_request_agent(
        requests=requests,
        disaster_report=disaster_report,
        cycle_id=cycle_id,
        raw_caller=raw_caller,
    )

    # Step 3: Resource Management Agent (consumes Agent 2 batch; non-binding)
    resource_report, log_3 = run_resource_management_agent(
        prioritized_batch=sos_batch,
        resources=resources,
        vehicles=vehicles,
        cycle_id=cycle_id,
        raw_caller=raw_caller,
    )

    # Step 4: Route Planning Agent (consumes Agents 1 & 3; Dijkstra on simulated roads)
    route_report, log_4 = run_route_planning_agent(
        resource_report=resource_report,
        disaster_report=disaster_report,
        road_segments=road_segments,
        cycle_id=cycle_id,
        raw_caller=raw_caller,
    )

    # Step 5: Central Coordination Agent (synthesizes Agents 1-4 -> PENDING_APPROVAL plan)
    action_plan, log_5 = run_central_coordination_agent(
        disaster_report=disaster_report,
        sos_batch=sos_batch,
        resource_report=resource_report,
        route_report=route_report,
        cycle_id=cycle_id,
        plan_id=plan_id,
        raw_caller=raw_caller,
    )

    existing_plans.append(action_plan.model_dump())
    existing_logs.extend(
        [
            log_1.model_dump(),
            log_2.model_dump(),
            log_3.model_dump(),
            log_4.model_dump(),
            log_5.model_dump(),
        ]
    )

    # Update agent status indicators to reflect live Stage 2C pipeline execution
    reports_by_order = {
        1: (disaster_report.execution_mode, disaster_report.situation_brief),
        2: (sos_batch.execution_mode, sos_batch.triage_summary),
        3: (resource_report.execution_mode, resource_report.summary),
        4: (route_report.execution_mode, route_report.summary),
        5: (action_plan.execution_mode, f"{plan_id} waiting in PENDING_APPROVAL"),
    }
    for agent_card in next_state.get("agents", []):
        order = agent_card.get("order")
        if order in reports_by_order:
            mode, signal = reports_by_order[order]
            agent_card["is_ai_active"] = True
            agent_card["status"] = (
                "WAITING_APPROVAL"
                if order == 5
                else ("ACTIVE_GEMINI" if mode == "LIVE_GEMINI" else "ACTIVE_FALLBACK")
            )
            agent_card["mode_label"] = (
                "Live Gemini Structured Reasoning (Simulated Data)"
                if mode == "LIVE_GEMINI"
                else "Rule-Based Fallback Mode (Gemini-Ready)"
            )
            agent_card["last_signal"] = signal

    next_state["last_updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return next_state, action_plan
