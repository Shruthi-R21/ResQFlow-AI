"""Agent 2: Emergency Request Agent — triages & prioritizes simulated SOS requests."""

import json
from datetime import datetime, timezone
from typing import Callable, List, Literal, Optional

from pydantic import BaseModel, Field

from agents.disaster_monitor import DisasterMonitorReport
from gemini_client import generate_structured_with_fallback
from models import AgentLogEntry, EmergencyRequest

PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}


class SOSTriageAIOutput(BaseModel):
    """Structured triage result for a newly submitted free-text SOS message."""

    category: Literal["MEDICAL", "RESCUE", "FOOD_WATER", "SHELTER"]
    priority: Literal["P1", "P2", "P3", "P4"]
    urgency_reason: str


class PrioritizedRequestItem(BaseModel):
    request_id: str
    location_name: str
    people_count: int = Field(ge=1)
    category: Literal["MEDICAL", "RESCUE", "FOOD_WATER", "SHELTER"]
    priority: Literal["P1", "P2", "P3", "P4"]
    urgency_score: int = Field(ge=1, le=100)
    needed_item_type: Literal["MEDICAL", "WATER", "FOOD", "RESCUE_TEAM"]
    recommended_quantity: int = Field(ge=1)
    urgency_reason: str


class EmergencyBatchAIOutput(BaseModel):
    """Structured batch prioritization output expected from Gemini or fallback."""

    prioritized_requests: List[PrioritizedRequestItem] = Field(default_factory=list)
    triage_summary: str
    reasoning_points: List[str] = Field(default_factory=list)


class PrioritizedSOSBatch(EmergencyBatchAIOutput):
    """Validated prioritized batch passed downstream to Agents 3, 4, and 5."""

    cycle_id: str
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    is_simulated: bool = True


def _deterministic_triage_message(
    raw_message: str, location_name: str, people_count: int
) -> SOSTriageAIOutput:
    """Rule-based fallback to classify a free-text SOS message."""
    text = f"{raw_message} {location_name}".lower()

    if any(k in text for k in ("insulin", "oxygen", "trauma", "injured", "bleeding", "clinic", "medical")):
        category = "MEDICAL"
    elif any(k in text for k in ("trapped", "rooftop", "boat", "rising tide", "rescue", "collapsed")):
        category = "RESCUE"
    elif any(k in text for k in ("blanket", "lantern", "shelter", "bed", "roof")):
        category = "SHELTER"
    else:
        category = "FOOD_WATER"

    if any(k in text for k in ("urgent", "immediately", "trapped", "insulin", "oxygen", "critical", "life")):
        priority = "P1"
        reason = "Life-safety or urgent medical keywords detected in simulated SOS."
    elif category in {"MEDICAL", "RESCUE"} or people_count >= 30:
        priority = "P2"
        reason = f"High-impact {category} need affecting {people_count} people."
    elif category == "FOOD_WATER":
        priority = "P3"
        reason = "Essential food/water supply need without immediate life-threat indicator."
    else:
        priority = "P4"
        reason = "Routine shelter comfort/support request."

    return SOSTriageAIOutput(category=category, priority=priority, urgency_reason=reason)


def triage_new_sos_request(
    *,
    request_id: str,
    caller_name: str,
    location_name: str,
    people_count: int,
    raw_message: str,
    lat: float = 13.0800,
    lng: float = 80.2650,
    raw_caller: Optional[Callable] = None,
) -> tuple[EmergencyRequest, Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]]:
    """Classify and prioritize a newly submitted simulated SOS request."""
    system_instruction = (
        "You are the Emergency Request Agent. Classify the simulated SOS message into "
        "category (MEDICAL, RESCUE, FOOD_WATER, SHELTER) and priority (P1 highest to P4 lowest)."
    )
    prompt = (
        f"Location: {location_name}\n"
        f"People affected: {people_count}\n"
        f"SOS Message: {raw_message}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=SOSTriageAIOutput,
        fallback_fn=lambda: _deterministic_triage_message(
            raw_message, location_name, people_count
        ),
        raw_caller=raw_caller,
    )

    msg = raw_message.strip()
    if "[SIMULATED" not in msg.upper():
        msg = f"[SIMULATED SOS] {msg}"

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    req = EmergencyRequest(
        id=request_id,
        caller_name=caller_name.strip(),
        location_name=location_name.strip(),
        lat=lat,
        lng=lng,
        people_count=people_count,
        category=result.data.category,
        priority=result.data.priority,
        raw_message=msg,
        status="PENDING",
        created_at=now_iso,
        is_simulated=True,
    )
    return req, result.execution_mode


def _infer_needed_item(req: dict) -> tuple[Literal["MEDICAL", "WATER", "FOOD", "RESCUE_TEAM"], int]:
    """Determine primary supply type and sensible simulated dispatch quantity."""
    cat = req.get("category", "FOOD_WATER")
    people = max(1, int(req.get("people_count", 1)))
    msg = req.get("raw_message", "").lower()

    if cat == "MEDICAL":
        return "MEDICAL", max(5, min(25, (people + 2) // 3))
    if cat == "RESCUE":
        return "RESCUE_TEAM", 1
    if "water" in msg or "drinking" in msg:
        return "WATER", min(1000, people * 10)
    return "FOOD", min(300, people * 3)


def _deterministic_batch_prioritization(
    requests: list[dict], disaster_report: DisasterMonitorReport
) -> EmergencyBatchAIOutput:
    """Rule-based prioritization using priority tier, people count, and disaster zone overlap."""
    pending = [r for r in requests if r.get("status") == "PENDING"]
    critical_zone_tokens = {
        token.lower()
        for zone in disaster_report.critical_zones
        for token in zone.split()
        if len(token) > 3
    }

    scored_items: List[PrioritizedRequestItem] = []
    for req in pending:
        priority = req.get("priority", "P3")
        base_score = {"P1": 85, "P2": 65, "P3": 40, "P4": 20}.get(priority, 30)
        people = int(req.get("people_count", 1))
        loc = req.get("location_name", "")
        zone_overlap = any(tok in loc.lower() for tok in critical_zone_tokens)

        score = min(100, base_score + min(10, people // 8) + (5 if zone_overlap else 0))
        needed_type, qty = _infer_needed_item(req)

        reason = (
            f"Priority {priority} ({req.get('category')}) for {people} people"
            + (" inside critical disaster zone." if zone_overlap else ".")
        )
        scored_items.append(
            PrioritizedRequestItem(
                request_id=req["id"],
                location_name=loc,
                people_count=people,
                category=req.get("category", "FOOD_WATER"),
                priority=priority,
                urgency_score=score,
                needed_item_type=needed_type,
                recommended_quantity=qty,
                urgency_reason=reason,
            )
        )

    scored_items.sort(
        key=lambda item: (PRIORITY_ORDER.get(item.priority, 9), -item.urgency_score)
    )

    p1_count = sum(1 for i in scored_items if i.priority == "P1")
    summary = (
        f"[SIMULATED] Ranked {len(scored_items)} pending SOS request(s) "
        f"({p1_count} P1 critical) aligned with Agent 1 threat brief."
    )
    reasoning = [
        f"Filtered {len(requests)} total SOS records down to {len(scored_items)} PENDING requests.",
        f"Cross-referenced Agent 1 critical zones ({', '.join(disaster_report.critical_zones) or 'None'}) to boost overlapping emergencies.",
        f"Top priority target: {scored_items[0].request_id} at {scored_items[0].location_name}."
        if scored_items
        else "No pending SOS requests require dispatch.",
    ]

    return EmergencyBatchAIOutput(
        prioritized_requests=scored_items,
        triage_summary=summary,
        reasoning_points=reasoning,
    )


def run_emergency_request_agent(
    *,
    requests: list[dict],
    disaster_report: DisasterMonitorReport,
    cycle_id: str,
    raw_caller: Optional[Callable] = None,
) -> tuple[PrioritizedSOSBatch, AgentLogEntry]:
    """Run Agent 2 using Agent 1's disaster context and pass ranked needs to Agent 3."""
    pending = [r for r in requests if r.get("status") == "PENDING"]
    system_instruction = (
        "You are the Emergency Request Agent in a simulated disaster response platform. "
        "Prioritize ONLY the provided PENDING simulated SOS requests from P1 (most urgent) to P4, "
        "using the Disaster Monitoring Agent's affected zones as context."
    )
    prompt = (
        f"Agent 1 Threat Level: {disaster_report.overall_threat_level}\n"
        f"Agent 1 Critical Zones: {json.dumps(disaster_report.critical_zones)}\n"
        f"Pending Simulated SOS Requests: {json.dumps(pending)}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=EmergencyBatchAIOutput,
        fallback_fn=lambda: _deterministic_batch_prioritization(requests, disaster_report),
        raw_caller=raw_caller,
    )

    # Guardrail: keep only valid pending request IDs so AI cannot invent fake IDs
    valid_ids = {r["id"] for r in pending}
    filtered_items = [
        item for item in result.data.prioritized_requests if item.request_id in valid_ids
    ]
    if pending and not filtered_items:
        fallback_batch = _deterministic_batch_prioritization(requests, disaster_report)
        filtered_items = fallback_batch.prioritized_requests

    batch = PrioritizedSOSBatch(
        prioritized_requests=filtered_items,
        triage_summary=result.data.triage_summary,
        reasoning_points=result.data.reasoning_points,
        cycle_id=cycle_id,
        execution_mode=result.execution_mode,
        is_simulated=True,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reasoning = list(batch.reasoning_points)
    if result.fallback_reason:
        reasoning.append(f"Mode note: {result.fallback_reason}")

    log = AgentLogEntry(
        id=f"LOG-{cycle_id}-A2",
        cycle_id=cycle_id,
        agent_order=2,
        agent_name="Emergency Request Agent",
        execution_mode=result.execution_mode,
        input_summary=(
            f"{len(pending)} pending simulated SOS requests + Agent 1 brief ({disaster_report.overall_threat_level})"
        ),
        decision_summary=batch.triage_summary,
        reasoning_points=reasoning,
        handoff_target="Resource Management Agent",
        latency_ms=result.latency_ms,
        timestamp=now_iso,
        is_simulated=True,
    )
    return batch, log
