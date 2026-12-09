"""Agent 3: Resource Management Agent — non-binding supply matching & shortage checks."""

import json
from datetime import datetime, timezone
from typing import Callable, List, Literal, Optional

from pydantic import BaseModel, Field

from agents.emergency_request import PrioritizedRequestItem, PrioritizedSOSBatch
from gemini_client import generate_structured_with_fallback
from models import AgentLogEntry


class ResourceAllocationCandidate(BaseModel):
    """Non-binding recommended supply allocation for a single SOS request."""

    request_id: str
    location_name: str
    priority: Literal["P1", "P2", "P3", "P4"]
    item_id: str
    item_name: str
    item_type: Literal["FOOD", "WATER", "MEDICAL"]
    depot_name: str
    recommended_quantity: int = Field(ge=0)
    requested_quantity: int = Field(ge=0)
    unit: str
    vehicle_callsign: str
    fulfillment_status: Literal["FULL", "PARTIAL", "SHORTAGE"]
    is_binding: bool = False


class ResourceAdvisorAIOutput(BaseModel):
    """Structured narrative & trade-off guidance from Gemini or fallback."""

    summary: str
    reasoning_points: List[str] = Field(default_factory=list)
    conservation_notes: List[str] = Field(default_factory=list)


class ResourceAllocationReport(BaseModel):
    """Validated report passed downstream to Agents 4 and 5."""

    cycle_id: str
    allocations: List[ResourceAllocationCandidate] = Field(default_factory=list)
    shortage_warnings: List[str] = Field(default_factory=list)
    low_stock_items: List[str] = Field(default_factory=list)
    summary: str
    reasoning_points: List[str] = Field(default_factory=list)
    conservation_notes: List[str] = Field(default_factory=list)
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    is_binding: bool = False
    is_simulated: bool = True


def _pick_vehicle(
    depot_name: str,
    needed_type: str,
    vehicles: list[dict],
    used_callsigns: set[str],
) -> str:
    """Pick a plausible vehicle callsign without mutating vehicle state."""
    preferred_types = {
        "MEDICAL": ("AMBULANCE", "SUPPLY_TRUCK"),
        "WATER": ("WATER_TANKER", "SUPPLY_TRUCK"),
        "FOOD": ("SUPPLY_TRUCK", "WATER_TANKER"),
        "RESCUE_TEAM": ("RESCUE_BOAT", "AMBULANCE", "SUPPLY_TRUCK"),
    }.get(needed_type, ("SUPPLY_TRUCK",))

    # Prefer standby vehicles at the same depot first, then any matching vehicle
    for status_pref in ("STANDBY", "EN_ROUTE", "DELIVERING"):
        for vtype in preferred_types:
            for v in vehicles:
                cs = v.get("callsign", "")
                if (
                    cs not in used_callsigns
                    and v.get("status") == status_pref
                    and v.get("vehicle_type") == vtype
                    and v.get("depot_name") == depot_name
                ):
                    used_callsigns.add(cs)
                    return cs

    for status_pref in ("STANDBY", "EN_ROUTE", "DELIVERING"):
        for v in vehicles:
            cs = v.get("callsign", "")
            if cs not in used_callsigns and v.get("status") == status_pref:
                used_callsigns.add(cs)
                return cs

    return "UNASSIGNED-POOL"


def _compute_non_binding_allocations(
    prioritized_batch: PrioritizedSOSBatch,
    resources: list[dict],
    vehicles: list[dict],
) -> tuple[List[ResourceAllocationCandidate], List[str], List[str]]:
    """
    Deterministically match prioritized SOS requests against simulated inventory.
    Uses a temporary in-memory remaining map so stored inventory is NEVER mutated.
    """
    remaining_by_id = {
        r["id"]: max(0, int(r.get("quantity_available", 0))) for r in resources
    }
    low_stock_items: List[str] = [
        f"{r['item_name']} at {r['depot_name']} ({r['quantity_available']} < min {r['min_threshold']} {r['unit']})"
        for r in resources
        if r.get("quantity_available", 0) < r.get("min_threshold", 0)
    ]
    shortage_warnings: List[str] = []
    allocations: List[ResourceAllocationCandidate] = []
    used_callsigns: set[str] = set()

    for req in prioritized_batch.prioritized_requests:
        target_type = "MEDICAL" if req.needed_item_type == "RESCUE_TEAM" else req.needed_item_type
        requested_qty = req.recommended_quantity

        candidates = [
            r
            for r in resources
            if r.get("item_type") == target_type and remaining_by_id.get(r["id"], 0) > 0
        ]
        # Fallback to any available item if exact type is completely exhausted
        if not candidates:
            candidates = [r for r in resources if remaining_by_id.get(r["id"], 0) > 0]

        if not candidates:
            shortage_warnings.append(
                f"SHORTAGE for {req.request_id} ({req.location_name}): no {target_type} stock available in simulated depots."
            )
            allocations.append(
                ResourceAllocationCandidate(
                    request_id=req.request_id,
                    location_name=req.location_name,
                    priority=req.priority,
                    item_id="NONE",
                    item_name=f"Unavailable ({target_type})",
                    item_type=target_type if target_type in {"FOOD", "WATER", "MEDICAL"} else "MEDICAL",
                    depot_name="No Stocked Depot",
                    recommended_quantity=0,
                    requested_quantity=requested_qty,
                    unit="units",
                    vehicle_callsign="UNASSIGNED",
                    fulfillment_status="SHORTAGE",
                    is_binding=False,
                )
            )
            continue

        # Choose depot with highest remaining stock of matching type
        best = max(candidates, key=lambda r: remaining_by_id.get(r["id"], 0))
        available = remaining_by_id[best["id"]]
        allocated = min(requested_qty, available)
        remaining_by_id[best["id"]] = available - allocated

        if allocated < requested_qty:
            status = "PARTIAL"
            shortage_warnings.append(
                f"INSUFFICIENT STOCK for {req.request_id}: requested {requested_qty} {best['unit']} of "
                f"{best['item_name']}, only {allocated} available at {best['depot_name']}."
            )
        else:
            status = "FULL"

        if remaining_by_id[best["id"]] < best.get("min_threshold", 0):
            warn = (
                f"POST-PLAN LOW STOCK: {best['item_name']} at {best['depot_name']} would drop to "
                f"{remaining_by_id[best['id']]} {best['unit']} (threshold {best['min_threshold']})."
            )
            if warn not in shortage_warnings:
                shortage_warnings.append(warn)

        callsign = _pick_vehicle(
            best["depot_name"], req.needed_item_type, vehicles, used_callsigns
        )
        allocations.append(
            ResourceAllocationCandidate(
                request_id=req.request_id,
                location_name=req.location_name,
                priority=req.priority,
                item_id=best["id"],
                item_name=best["item_name"],
                item_type=best["item_type"],
                depot_name=best["depot_name"],
                recommended_quantity=allocated,
                requested_quantity=requested_qty,
                unit=best["unit"],
                vehicle_callsign=callsign,
                fulfillment_status=status,
                is_binding=False,
            )
        )

    return allocations, shortage_warnings, low_stock_items


def _deterministic_resource_narrative(
    allocations: List[ResourceAllocationCandidate],
    shortage_warnings: List[str],
    low_stock_items: List[str],
) -> ResourceAdvisorAIOutput:
    """Rule-based summary of non-binding supply proposals."""
    full_count = sum(1 for a in allocations if a.fulfillment_status == "FULL")
    partial_or_short = len(allocations) - full_count
    summary = (
        f"[SIMULATED] Prepared {len(allocations)} non-binding supply recommendation(s) "
        f"({full_count} full, {partial_or_short} partial/shortage); stock unchanged pending approval."
    )
    reasoning = [
        f"Matched {len(allocations)} prioritized SOS request(s) from Agent 2 without deducting live inventory.",
        f"Detected {len(low_stock_items)} item(s) already below safety threshold and {len(shortage_warnings)} allocation warning(s).",
        "All allocations remain non-binding proposals until human approval.",
    ]
    notes = (
        ["Prioritize medical resupply for Westside Medical Cache."]
        if low_stock_items
        else ["Simulated depot stock levels are within operating thresholds."]
    )
    return ResourceAdvisorAIOutput(
        summary=summary,
        reasoning_points=reasoning,
        conservation_notes=notes,
    )


def run_resource_management_agent(
    *,
    prioritized_batch: PrioritizedSOSBatch,
    resources: list[dict],
    vehicles: list[dict],
    cycle_id: str,
    raw_caller: Optional[Callable] = None,
) -> tuple[ResourceAllocationReport, AgentLogEntry]:
    """Run Agent 3 and pass non-binding depot-to-SOS proposals to Agent 4."""
    allocations, shortage_warnings, low_stock_items = _compute_non_binding_allocations(
        prioritized_batch, resources, vehicles
    )

    system_instruction = (
        "You are the Resource Management Agent in a simulated disaster coordination prototype. "
        "Summarize the pre-computed non-binding supply matches, shortages, and conservation advice. "
        "Never claim stock has already been deducted or dispatched."
    )
    prompt = (
        f"Allocations: {json.dumps([a.model_dump() for a in allocations])}\n"
        f"Shortage Warnings: {json.dumps(shortage_warnings)}\n"
        f"Existing Low Stock Items: {json.dumps(low_stock_items)}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=ResourceAdvisorAIOutput,
        fallback_fn=lambda: _deterministic_resource_narrative(
            allocations, shortage_warnings, low_stock_items
        ),
        raw_caller=raw_caller,
    )

    report = ResourceAllocationReport(
        cycle_id=cycle_id,
        allocations=allocations,
        shortage_warnings=shortage_warnings,
        low_stock_items=low_stock_items,
        summary=result.data.summary,
        reasoning_points=result.data.reasoning_points,
        conservation_notes=result.data.conservation_notes,
        execution_mode=result.execution_mode,
        is_binding=False,
        is_simulated=True,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reasoning = list(report.reasoning_points)
    if result.fallback_reason:
        reasoning.append(f"Mode note: {result.fallback_reason}")

    log = AgentLogEntry(
        id=f"LOG-{cycle_id}-A3",
        cycle_id=cycle_id,
        agent_order=3,
        agent_name="Resource Management Agent",
        execution_mode=result.execution_mode,
        input_summary=(
            f"{len(prioritized_batch.prioritized_requests)} prioritized SOS request(s) from Agent 2, "
            f"{len(resources)} simulated depot item(s)"
        ),
        decision_summary=report.summary,
        reasoning_points=reasoning,
        handoff_target="Route Planning Agent",
        latency_ms=result.latency_ms,
        timestamp=now_iso,
        is_simulated=True,
    )
    return report, log
