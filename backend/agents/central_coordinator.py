"""Agent 5: Central Coordination Agent — synthesizes all 4 agents into a pending ActionPlan."""

import json
from datetime import datetime, timezone
from typing import Callable, List, Optional

from pydantic import BaseModel, Field

from agents.disaster_monitor import DisasterMonitorReport
from agents.emergency_request import PrioritizedSOSBatch
from agents.resource_manager import ResourceAllocationReport
from agents.route_planner import RouteEvaluationReport
from gemini_client import generate_structured_with_fallback
from models import ActionPlan, AgentLogEntry, ProposedDispatch


class CoordinatorAIOutput(BaseModel):
    """Structured executive synthesis returned by Gemini or deterministic fallback."""

    summary: str
    rationale: str
    conflict_resolutions: List[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)
    reasoning_points: List[str] = Field(default_factory=list)


def _build_proposed_dispatches(
    resource_report: ResourceAllocationReport,
    route_report: RouteEvaluationReport,
) -> List[ProposedDispatch]:
    """Combine non-binding supply allocations with deterministic Dijkstra route evaluations."""
    route_by_req = {e.request_id: e for e in route_report.evaluations}
    dispatches: List[ProposedDispatch] = []

    for idx, alloc in enumerate(resource_report.allocations, start=1):
        route = route_by_req.get(alloc.request_id)
        if route is None:
            route_nodes: List[str] = []
            seg_ids: List[str] = []
            dist_km = 0.0
            eta = 0
            r_status = "ROAD_CUT_OFF"
            r_summary = "[SIMULATED & UNVERIFIED] No route evaluation available."
        else:
            route_nodes = route.route_nodes
            seg_ids = route.road_segment_ids
            dist_km = route.total_distance_km
            eta = route.estimated_minutes
            r_status = route.route_status
            r_summary = route.route_summary

        dispatches.append(
            ProposedDispatch(
                dispatch_id=f"PROP-{idx:03d}",
                request_id=alloc.request_id,
                location_name=alloc.location_name,
                item_id=alloc.item_id,
                item_name=alloc.item_name,
                depot_name=alloc.depot_name,
                quantity=alloc.recommended_quantity,
                unit=alloc.unit,
                vehicle_callsign=alloc.vehicle_callsign,
                route_nodes=route_nodes,
                road_segment_ids=seg_ids,
                distance_km=dist_km,
                route_summary=r_summary,
                eta_minutes=eta,
                route_status=r_status,
                data_provenance="SIMULATED_UNVERIFIED_ROAD_NETWORK",
            )
        )

    return dispatches


def _deterministic_coordination_synthesis(
    *,
    disaster_report: DisasterMonitorReport,
    sos_batch: PrioritizedSOSBatch,
    resource_report: ResourceAllocationReport,
    route_report: RouteEvaluationReport,
    dispatches: List[ProposedDispatch],
) -> CoordinatorAIOutput:
    """Rule-based fallback synthesis across all 4 upstream agent reports."""
    conflicts: List[str] = []
    if resource_report.shortage_warnings:
        conflicts.append(
            f"Resolved supply contention by prioritizing P1 requests first ({len(resource_report.shortage_warnings)} stock warning(s))."
        )
    if route_report.cut_off_requests:
        conflicts.append(
            f"Flagged road cut-off for {', '.join(route_report.cut_off_requests)}; requires human review for non-road/boat dispatch."
        )
    if not conflicts:
        conflicts.append(
            "No blocking resource or road conflicts among eligible simulated routes."
        )

    reachable = sum(1 for d in dispatches if d.route_status != "ROAD_CUT_OFF" and d.quantity > 0)
    confidence = 0.82 if not route_report.cut_off_requests and not resource_report.shortage_warnings else 0.72

    summary = (
        f"[SIMULATED PROPOSAL] Coordinated {len(dispatches)} relief recommendation(s) "
        f"({reachable} with eligible simulated road routes) under {disaster_report.overall_threat_level} threat — "
        f"awaiting human approval."
    )
    rationale = (
        f"Combined Agent 1 ({len(disaster_report.critical_zones)} critical zone(s)), "
        f"Agent 2 ({len(sos_batch.prioritized_requests)} ranked SOS request(s)), "
        f"Agent 3 ({len(resource_report.allocations)} non-binding depot match(es)), and "
        f"Agent 4 ({len(route_report.excluded_segments)} impassable road(s) avoided)."
    )
    reasoning = [
        f"Ingested reports from Agents 1-4 for {len(dispatches)} pending SOS target(s).",
        *conflicts,
        "Plan locked in PENDING_APPROVAL: no stock deducted or real-world dispatch performed.",
    ]

    return CoordinatorAIOutput(
        summary=summary,
        rationale=rationale,
        conflict_resolutions=conflicts,
        confidence_score=confidence,
        reasoning_points=reasoning,
    )


def run_central_coordination_agent(
    *,
    disaster_report: DisasterMonitorReport,
    sos_batch: PrioritizedSOSBatch,
    resource_report: ResourceAllocationReport,
    route_report: RouteEvaluationReport,
    cycle_id: str,
    plan_id: str,
    raw_caller: Optional[Callable] = None,
) -> tuple[ActionPlan, AgentLogEntry]:
    """Run Agent 5 to synthesize a unified ActionPlan strictly in PENDING_APPROVAL status."""
    dispatches = _build_proposed_dispatches(resource_report, route_report)

    system_instruction = (
        "You are the Central Coordination Agent in a simulated disaster response prototype. "
        "Synthesize the 4 upstream agent reports into an executive recommendation. "
        "Never claim real-world dispatch or verified physical road safety; emphasize human approval."
    )
    prompt = (
        f"Agent 1 Threat: {disaster_report.situation_brief}\n"
        f"Agent 2 SOS Summary: {sos_batch.triage_summary}\n"
        f"Agent 3 Resource Summary: {resource_report.summary}\n"
        f"Agent 4 Route Summary: {route_report.summary}\n"
        f"Proposed Dispatches: {json.dumps([d.model_dump() for d in dispatches])}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=CoordinatorAIOutput,
        fallback_fn=lambda: _deterministic_coordination_synthesis(
            disaster_report=disaster_report,
            sos_batch=sos_batch,
            resource_report=resource_report,
            route_report=route_report,
            dispatches=dispatches,
        ),
        raw_caller=raw_caller,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    plan = ActionPlan(
        id=plan_id,
        cycle_id=cycle_id,
        summary=result.data.summary,
        rationale=result.data.rationale,
        conflict_resolutions=result.data.conflict_resolutions,
        proposed_dispatches=dispatches,
        shortage_warnings=resource_report.shortage_warnings,
        confidence_score=result.data.confidence_score,
        status="PENDING_APPROVAL",
        execution_mode=result.execution_mode,
        created_at=now_iso,
        is_simulated=True,
    )

    reasoning = list(result.data.reasoning_points)
    if result.fallback_reason:
        reasoning.append(f"Mode note: {result.fallback_reason}")

    log = AgentLogEntry(
        id=f"LOG-{cycle_id}-A5",
        cycle_id=cycle_id,
        agent_order=5,
        agent_name="Central Coordination Agent",
        execution_mode=result.execution_mode,
        input_summary="Combined structured reports from Agents 1, 2, 3, and 4",
        decision_summary=plan.summary,
        reasoning_points=reasoning,
        handoff_target="Human Operator (Approval Gate)",
        latency_ms=result.latency_ms,
        timestamp=now_iso,
        is_simulated=True,
    )
    return plan, log
