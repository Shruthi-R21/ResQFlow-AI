"""Agent 4: Route Planning Agent — deterministic Dijkstra pathing on simulated roads."""

import heapq
import json
from datetime import datetime, timezone
from typing import Callable, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from agents.disaster_monitor import DisasterMonitorReport
from agents.resource_manager import ResourceAllocationReport
from gemini_client import generate_structured_with_fallback
from models import AgentLogEntry

EXCLUDED_CONDITIONS = {"FLOODED", "BLOCKED"}
CONGESTED_MULTIPLIER = 1.8


class RouteEvaluation(BaseModel):
    """Deterministic simulated route evaluation for one depot-to-destination leg."""

    request_id: str
    from_depot: str
    to_location: str
    route_nodes: List[str] = Field(default_factory=list)
    road_segment_ids: List[str] = Field(default_factory=list)
    road_segment_names: List[str] = Field(default_factory=list)
    total_distance_km: float = Field(default=0.0, ge=0.0)
    estimated_minutes: int = Field(default=0, ge=0)
    route_status: Literal[
        "ELIGIBLE_SIMULATED_UNVERIFIED",
        "CONGESTED_SIMULATED_UNVERIFIED",
        "ROAD_CUT_OFF",
    ]
    route_summary: str
    data_provenance: str = "SIMULATED_UNVERIFIED_ROAD_NETWORK"
    safety_notice: str = (
        "SIMULATED & UNVERIFIED: Route is computed solely from simulated road data "
        "and is NOT verified as physically safe."
    )
    is_simulated: bool = True
    verified_by_human: bool = False


class RouteAdvisorAIOutput(BaseModel):
    """Structured narrative summary produced by Gemini or deterministic fallback."""

    summary: str
    reasoning_points: List[str] = Field(default_factory=list)


class RouteEvaluationReport(BaseModel):
    """Validated route evaluation report passed downstream to Agent 5."""

    cycle_id: str
    evaluations: List[RouteEvaluation] = Field(default_factory=list)
    cut_off_requests: List[str] = Field(default_factory=list)
    excluded_segments: List[str] = Field(default_factory=list)
    summary: str
    reasoning_points: List[str] = Field(default_factory=list)
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    safety_disclaimer: str = (
        "All evaluated routes are SIMULATED and UNVERIFIED. Actual road conditions "
        "and physical safety are not guaranteed."
    )
    is_simulated: bool = True


def find_shortest_eligible_route(
    from_node: str, to_node: str, road_segments: list[dict]
) -> dict:
    """
    Deterministic Dijkstra shortest-cost path over simulated road_segments.
    Completely excludes FLOODED and BLOCKED segments.
    """
    if not from_node or not to_node or from_node == "No Stocked Depot":
        return {
            "reachable": False,
            "nodes": [],
            "segment_ids": [],
            "segment_names": [],
            "distance_km": 0.0,
            "cost_minutes": 0,
            "has_congested": False,
        }

    if from_node == to_node:
        return {
            "reachable": True,
            "nodes": [from_node],
            "segment_ids": [],
            "segment_names": [],
            "distance_km": 0.0,
            "cost_minutes": 0,
            "has_congested": False,
        }

    adjacency: Dict[str, List[Tuple[str, dict, float]]] = {}
    for seg in road_segments:
        condition = seg.get("condition", "CLEAR")
        if condition in EXCLUDED_CONDITIONS:
            continue

        base_min = float(seg.get("base_minutes", 5))
        weight = base_min * CONGESTED_MULTIPLIER if condition == "CONGESTED" else base_min

        u = seg.get("from_node", "")
        v = seg.get("to_node", "")
        if not u or not v:
            continue
        adjacency.setdefault(u, []).append((v, seg, weight))
        adjacency.setdefault(v, []).append((u, seg, weight))

    if from_node not in adjacency:
        return {
            "reachable": False,
            "nodes": [],
            "segment_ids": [],
            "segment_names": [],
            "distance_km": 0.0,
            "cost_minutes": 0,
            "has_congested": False,
        }

    # Priority queue entries: (total_cost, current_node)
    heap: List[Tuple[float, str]] = [(0.0, from_node)]
    best_cost: Dict[str, float] = {from_node: 0.0}
    parent: Dict[str, Tuple[str, dict]] = {}

    while heap:
        curr_cost, node = heapq.heappop(heap)
        if node == to_node:
            break
        if curr_cost > best_cost.get(node, float("inf")):
            continue

        for neighbor, seg, weight in adjacency.get(node, []):
            new_cost = curr_cost + weight
            if new_cost < best_cost.get(neighbor, float("inf")):
                best_cost[neighbor] = new_cost
                parent[neighbor] = (node, seg)
                heapq.heappush(heap, (new_cost, neighbor))

    if to_node not in best_cost:
        return {
            "reachable": False,
            "nodes": [],
            "segment_ids": [],
            "segment_names": [],
            "distance_km": 0.0,
            "cost_minutes": 0,
            "has_congested": False,
        }

    # Reconstruct path
    nodes: List[str] = [to_node]
    seg_ids: List[str] = []
    seg_names: List[str] = []
    total_km = 0.0
    has_congested = False

    cursor = to_node
    while cursor != from_node:
        prev_node, seg = parent[cursor]
        nodes.append(prev_node)
        seg_ids.append(seg["id"])
        seg_names.append(seg["name"])
        total_km += float(seg.get("distance_km", 0.0))
        if seg.get("condition") == "CONGESTED":
            has_congested = True
        cursor = prev_node

    nodes.reverse()
    seg_ids.reverse()
    seg_names.reverse()

    return {
        "reachable": True,
        "nodes": nodes,
        "segment_ids": seg_ids,
        "segment_names": seg_names,
        "distance_km": round(total_km, 2),
        "cost_minutes": max(1, round(best_cost[to_node])),
        "has_congested": has_congested,
    }


def _evaluate_all_routes(
    resource_report: ResourceAllocationReport,
    road_segments: list[dict],
) -> tuple[List[RouteEvaluation], List[str], List[str]]:
    """Run Dijkstra evaluation for every allocation candidate."""
    excluded = [
        f"{s['id']} ({s['name']} - {s['condition']})"
        for s in road_segments
        if s.get("condition") in EXCLUDED_CONDITIONS
    ]
    evaluations: List[RouteEvaluation] = []
    cut_offs: List[str] = []

    for alloc in resource_report.allocations:
        path = find_shortest_eligible_route(
            alloc.depot_name, alloc.location_name, road_segments
        )
        if not path["reachable"]:
            cut_offs.append(alloc.request_id)
            evaluations.append(
                RouteEvaluation(
                    request_id=alloc.request_id,
                    from_depot=alloc.depot_name,
                    to_location=alloc.location_name,
                    route_nodes=[],
                    road_segment_ids=[],
                    road_segment_names=[],
                    total_distance_km=0.0,
                    estimated_minutes=0,
                    route_status="ROAD_CUT_OFF",
                    route_summary=(
                        f"[SIMULATED & UNVERIFIED] ROAD_CUT_OFF: No passable simulated road "
                        f"path from {alloc.depot_name} to {alloc.location_name} after excluding FLOODED/BLOCKED roads."
                    ),
                )
            )
            continue

        status: Literal["ELIGIBLE_SIMULATED_UNVERIFIED", "CONGESTED_SIMULATED_UNVERIFIED"] = (
            "CONGESTED_SIMULATED_UNVERIFIED"
            if path["has_congested"]
            else "ELIGIBLE_SIMULATED_UNVERIFIED"
        )
        seg_label = " -> ".join(path["segment_names"]) if path["segment_names"] else "On-site"
        evaluations.append(
            RouteEvaluation(
                request_id=alloc.request_id,
                from_depot=alloc.depot_name,
                to_location=alloc.location_name,
                route_nodes=path["nodes"],
                road_segment_ids=path["segment_ids"],
                road_segment_names=path["segment_names"],
                total_distance_km=path["distance_km"],
                estimated_minutes=path["cost_minutes"],
                route_status=status,
                route_summary=(
                    f"[SIMULATED & UNVERIFIED] {alloc.depot_name} -> {alloc.location_name} "
                    f"via {seg_label} ({path['distance_km']} km, est. {path['cost_minutes']}m; not verified safe)."
                ),
            )
        )

    return evaluations, cut_offs, excluded


def _deterministic_route_narrative(
    evaluations: List[RouteEvaluation],
    cut_offs: List[str],
    excluded: List[str],
) -> RouteAdvisorAIOutput:
    """Rule-based route summary preserving explicit simulated/unverified disclaimers."""
    reachable_count = len(evaluations) - len(cut_offs)
    summary = (
        f"[SIMULATED & UNVERIFIED] Evaluated {len(evaluations)} leg(s) with Dijkstra pathing: "
        f"{reachable_count} eligible simulated path(s), {len(cut_offs)} ROAD_CUT_OFF."
    )
    reasoning = [
        f"Excluded {len(excluded)} impassable FLOODED/BLOCKED simulated road segment(s).",
        f"Applied {CONGESTED_MULTIPLIER}x travel-time penalty on CONGESTED segments.",
        "All paths are simulated graph evaluations only and are NOT verified safe for real travel.",
    ]
    if cut_offs:
        reasoning.append(f"Road cut-off flagged for: {', '.join(cut_offs)}.")
    return RouteAdvisorAIOutput(summary=summary, reasoning_points=reasoning)


def run_route_planning_agent(
    *,
    resource_report: ResourceAllocationReport,
    disaster_report: DisasterMonitorReport,
    road_segments: list[dict],
    cycle_id: str,
    raw_caller: Optional[Callable] = None,
) -> tuple[RouteEvaluationReport, AgentLogEntry]:
    """Run Agent 4 with deterministic Dijkstra routing and pass results to Agent 5."""
    evaluations, cut_offs, excluded = _evaluate_all_routes(resource_report, road_segments)

    system_instruction = (
        "You are the Route Planning Agent in a simulated disaster platform. "
        "Summarize the deterministic Dijkstra route results below. "
        "Always describe routes as SIMULATED and UNVERIFIED; never claim a route is actually safe."
    )
    prompt = (
        f"Disaster Threat: {disaster_report.overall_threat_level}\n"
        f"Excluded Roads: {json.dumps(excluded)}\n"
        f"Evaluations: {json.dumps([e.model_dump() for e in evaluations])}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=RouteAdvisorAIOutput,
        fallback_fn=lambda: _deterministic_route_narrative(evaluations, cut_offs, excluded),
        raw_caller=raw_caller,
    )

    report = RouteEvaluationReport(
        cycle_id=cycle_id,
        evaluations=evaluations,
        cut_off_requests=cut_offs,
        excluded_segments=excluded,
        summary=result.data.summary,
        reasoning_points=result.data.reasoning_points,
        execution_mode=result.execution_mode,
        is_simulated=True,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reasoning = list(report.reasoning_points)
    if result.fallback_reason:
        reasoning.append(f"Mode note: {result.fallback_reason}")

    log = AgentLogEntry(
        id=f"LOG-{cycle_id}-A4",
        cycle_id=cycle_id,
        agent_order=4,
        agent_name="Route Planning Agent",
        execution_mode=result.execution_mode,
        input_summary=(
            f"{len(resource_report.allocations)} depot-to-SOS leg(s), "
            f"{len(road_segments)} simulated road segments"
        ),
        decision_summary=report.summary,
        reasoning_points=reasoning,
        handoff_target="Central Coordination Agent",
        latency_ms=result.latency_ms,
        timestamp=now_iso,
        is_simulated=True,
    )
    return report, log
