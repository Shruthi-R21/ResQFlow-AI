"""Human-in-the-Loop (HITL) approval gate and state mutation guardrails."""

from copy import deepcopy
from datetime import datetime, timezone

from models import AgentLogEntry, PlanDecisionRequest

FORBIDDEN_AI_REVIEWERS = {
    "ai",
    "ai agent",
    "agent",
    "gemini",
    "system",
    "bot",
    "auto",
    "orchestrator",
    "disaster monitoring agent",
    "emergency request agent",
    "resource management agent",
    "route planning agent",
    "central coordination agent",
}


class PlanNotFoundError(LookupError):
    """Raised when the requested ActionPlan ID does not exist."""


class PlanConflictError(ValueError):
    """Raised on duplicate review or insufficient stock during approval."""


class PlanValidationError(ValueError):
    """Raised on invalid modifications or non-human reviewer attempts."""


def _validate_human_reviewer(reviewer_name: str) -> str:
    """Block AI agents or automated systems from approving plans."""
    cleaned = reviewer_name.strip()
    lowered = cleaned.lower()
    if (
        not cleaned
        or lowered in FORBIDDEN_AI_REVIEWERS
        or lowered.startswith("agent-")
        or lowered.startswith("agent #")
        or "ai agent" in lowered
    ):
        raise PlanValidationError(
            "Human operator review required: AI agents or automated systems cannot approve plans."
        )
    return cleaned


def apply_plan_decision(
    state: dict, plan_id: str, decision_req: PlanDecisionRequest
) -> dict:
    """
    Apply a human operator's APPROVED, MODIFIED, or REJECTED decision to an ActionPlan.
    Validates all stock constraints atomically before mutating simulated inventory.
    """
    next_state = deepcopy(state)
    plans = next_state.get("action_plans", [])
    plan = next((p for p in plans if p.get("id") == plan_id), None)

    if plan is None:
        raise PlanNotFoundError(f"Action plan '{plan_id}' was not found.")

    if plan.get("status") != "PENDING_APPROVAL":
        raise PlanConflictError(
            f"Plan '{plan_id}' has already been reviewed (status: {plan.get('status')}). "
            "Duplicate approvals are blocked to prevent double inventory deduction."
        )

    reviewer = _validate_human_reviewer(decision_req.reviewer_name)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    notes = decision_req.operator_notes.strip()

    if decision_req.decision == "REJECTED":
        plan["status"] = "REJECTED"
        plan["reviewed_by"] = reviewer
        plan["reviewed_at"] = now_iso
        plan["operator_notes"] = notes

        next_state.setdefault("agent_logs", []).append(
            AgentLogEntry(
                id=f"LOG-{plan['cycle_id']}-OP-{len(next_state['agent_logs']) + 1}",
                cycle_id=plan["cycle_id"],
                agent_order=0,
                agent_name=f"Human Operator ({reviewer})",
                execution_mode="OPERATOR_DECISION",
                input_summary=f"Reviewed {plan_id} ({len(plan.get('proposed_dispatches', []))} proposed dispatch(es))",
                decision_summary=f"REJECTED {plan_id} — no simulated inventory or vehicle state modified.",
                reasoning_points=[
                    f"Decision: REJECTED by {reviewer}.",
                    f"Operator notes: {notes or 'None provided.'}",
                ],
                handoff_target="Audit Trail (Closed)",
                latency_ms=0,
                timestamp=now_iso,
                is_simulated=True,
            ).model_dump()
        )
        for card in next_state.get("agents", []):
            if card.get("order") == 5:
                card["status"] = "COMPLETED"
                card["last_signal"] = f"{plan_id} rejected by {reviewer} (stock unchanged)"
        next_state["last_updated"] = now_iso
        return next_state

    # Prepare dispatch list (apply operator edits if MODIFIED)
    dispatches = deepcopy(plan.get("proposed_dispatches", []))
    if decision_req.decision == "MODIFIED":
        if not decision_req.modified_dispatches:
            raise PlanValidationError(
                "MODIFIED decision requires 'modified_dispatches' with updated quantities."
            )
        valid_ids = {d["dispatch_id"] for d in dispatches}
        overrides_by_id = {}
        for mod in decision_req.modified_dispatches:
            if mod.dispatch_id not in valid_ids:
                raise PlanValidationError(
                    f"Unknown dispatch_id '{mod.dispatch_id}' in modified_dispatches."
                )
            overrides_by_id[mod.dispatch_id] = mod.quantity

        for disp in dispatches:
            if disp["dispatch_id"] in overrides_by_id:
                disp["quantity"] = overrides_by_id[disp["dispatch_id"]]

    # Atomic resource availability check BEFORE modifying state
    resources_by_id = {r["id"]: r for r in next_state.get("resources", [])}
    needed_by_item: dict[str, int] = {}
    for disp in dispatches:
        qty = int(disp.get("quantity", 0))
        item_id = disp.get("item_id", "NONE")
        if qty <= 0 or item_id == "NONE":
            continue
        needed_by_item[item_id] = needed_by_item.get(item_id, 0) + qty

    for item_id, total_needed in needed_by_item.items():
        res_item = resources_by_id.get(item_id)
        if res_item is None:
            raise PlanConflictError(
                f"Cannot approve {plan_id}: referenced resource '{item_id}' does not exist."
            )
        avail = int(res_item.get("quantity_available", 0))
        if total_needed > avail:
            raise PlanConflictError(
                f"Insufficient simulated stock for {res_item['item_name']} ({item_id}): "
                f"need {total_needed} {res_item['unit']}, only {avail} available."
            )

    # All validations passed — apply simulated inventory & dispatch updates
    for item_id, total_needed in needed_by_item.items():
        res_item = resources_by_id[item_id]
        res_item["quantity_available"] = int(res_item["quantity_available"]) - total_needed
        res_item["updated_at"] = now_iso

    requests_by_id = {r["id"]: r for r in next_state.get("requests", [])}
    vehicles_by_callsign = {v["callsign"]: v for v in next_state.get("vehicles", [])}
    committed_count = 0

    for disp in dispatches:
        qty = int(disp.get("quantity", 0))
        if qty <= 0:
            continue
        committed_count += 1

        req = requests_by_id.get(disp.get("request_id"))
        if req and req.get("status") == "PENDING":
            req["status"] = "DISPATCHED"

        veh = vehicles_by_callsign.get(disp.get("vehicle_callsign"))
        if veh and disp.get("route_status") != "ROAD_CUT_OFF":
            veh["status"] = "EN_ROUTE"
            veh["assigned_zone"] = disp["location_name"]
            veh["planned_route"] = disp["route_summary"]
            veh["eta_minutes"] = int(disp.get("eta_minutes", 0))

    plan["proposed_dispatches"] = dispatches
    plan["status"] = decision_req.decision
    plan["reviewed_by"] = reviewer
    plan["reviewed_at"] = now_iso
    plan["operator_notes"] = notes

    next_state.setdefault("agent_logs", []).append(
        AgentLogEntry(
            id=f"LOG-{plan['cycle_id']}-OP-{len(next_state['agent_logs']) + 1}",
            cycle_id=plan["cycle_id"],
            agent_order=0,
            agent_name=f"Human Operator ({reviewer})",
            execution_mode="OPERATOR_DECISION",
            input_summary=f"Reviewed {plan_id} ({len(dispatches)} proposed dispatch(es))",
            decision_summary=(
                f"{decision_req.decision} {plan_id} by {reviewer}: committed {committed_count} "
                f"simulated dispatch(es) and updated simulated depot inventory."
            ),
            reasoning_points=[
                f"Decision: {decision_req.decision} by {reviewer}.",
                f"Validated stock across {len(needed_by_item)} simulated depot item(s).",
                f"Operator notes: {notes or 'None provided.'}",
            ],
            handoff_target="Simulated Dispatch Log (Complete)",
            latency_ms=0,
            timestamp=now_iso,
            is_simulated=True,
        ).model_dump()
    )

    for card in next_state.get("agents", []):
        if card.get("order") == 5:
            card["status"] = "COMPLETED"
            card["last_signal"] = f"{plan_id} {decision_req.decision} by {reviewer}"

    next_state["last_updated"] = now_iso
    return next_state
