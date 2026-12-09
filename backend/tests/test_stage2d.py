"""Integration tests for Stage 2D: FastAPI endpoints & HITL approval workflow."""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main  # noqa: E402
import storage  # noqa: E402
from models import (  # noqa: E402
    CreateSOSRequest,
    DispatchOverride,
    PlanDecisionRequest,
    RoadConditionUpdate,
)


def test_stage2d_coordination_run_and_human_approval_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # 1. Existing Phase 1 health & dashboard preserved
    h_res = main.health_check()
    assert h_res["status"] == "ok"

    initial_dash = main.get_dashboard()
    initial_med_stock = next(
        r.quantity_available for r in initial_dash.resources if r.id == "RES-003"
    )

    # 2. Run 5-agent coordination -> plan must be PENDING_APPROVAL and stock untouched
    run_res = main.run_coordination()
    plan = run_res.plan
    assert plan.status == "PENDING_APPROVAL"
    assert plan.is_simulated is True
    assert len(run_res.dashboard.agent_logs) == 5

    after_run_med_stock = next(
        r.quantity_available
        for r in run_res.dashboard.resources
        if r.id == "RES-003"
    )
    assert after_run_med_stock == initial_med_stock

    # 3. AI self-approval is strictly blocked
    with pytest.raises(HTTPException) as ai_exc:
        main.submit_plan_decision(
            plan.id,
            PlanDecisionRequest(
                decision="APPROVED",
                reviewer_name="Central Coordination Agent",
                operator_notes="Auto approve",
            ),
        )
    assert ai_exc.value.status_code == 400
    assert "human operator review required" in ai_exc.value.detail.lower()

    # 4. Human approval deducts exact simulated inventory and logs decision
    approved_dash = main.submit_plan_decision(
        plan.id,
        PlanDecisionRequest(
            decision="APPROVED",
            reviewer_name="Commander Priya",
            operator_notes="Approved simulated P1 medical and water dispatches.",
        ),
    )
    updated_plan = next(p for p in approved_dash.action_plans if p.id == plan.id)
    assert updated_plan.status == "APPROVED"
    assert updated_plan.reviewed_by == "Commander Priya"
    assert updated_plan.reviewed_at is not None

    med_deducted = sum(
        d.quantity for d in plan.proposed_dispatches if d.item_id == "RES-003"
    )
    after_approve_med_stock = next(
        r.quantity_available for r in approved_dash.resources if r.id == "RES-003"
    )
    assert after_approve_med_stock == initial_med_stock - med_deducted
    assert any(
        log.execution_mode == "OPERATOR_DECISION" for log in approved_dash.agent_logs
    )

    # 5. Duplicate approval is blocked with 409 and does NOT deduct inventory twice
    with pytest.raises(HTTPException) as dup_exc:
        main.submit_plan_decision(
            plan.id,
            PlanDecisionRequest(
                decision="APPROVED",
                reviewer_name="Commander Priya",
            ),
        )
    assert dup_exc.value.status_code == 409

    dash_after_dup = main.get_dashboard()
    assert (
        next(r.quantity_available for r in dash_after_dup.resources if r.id == "RES-003")
        == after_approve_med_stock
    )


def test_stage2d_rejected_plan_never_deducts_inventory(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    before = main.get_dashboard().resources
    plan_id = main.run_coordination().plan.id

    rej_dash = main.submit_plan_decision(
        plan_id,
        PlanDecisionRequest(
            decision="REJECTED",
            reviewer_name="Ops Lead Ravi",
            operator_notes="Hold convoys until flood recedes.",
        ),
    )
    assert rej_dash.resources == before
    assert next(p for p in rej_dash.action_plans if p.id == plan_id).status == "REJECTED"


def test_stage2d_modified_decision_validation_and_atomic_stock_check(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    plan = main.run_coordination().plan
    first_disp = plan.proposed_dispatches[0]

    # Unknown dispatch_id rejected with 400
    with pytest.raises(HTTPException) as bad_id_exc:
        main.submit_plan_decision(
            plan.id,
            PlanDecisionRequest(
                decision="MODIFIED",
                reviewer_name="Ops Lead Ravi",
                modified_dispatches=[DispatchOverride(dispatch_id="PROP-999", quantity=2)],
            ),
        )
    assert bad_id_exc.value.status_code == 400

    # Quantity exceeding depot stock rejected with 409 and leaves plan PENDING_APPROVAL
    with pytest.raises(HTTPException) as stock_exc:
        main.submit_plan_decision(
            plan.id,
            PlanDecisionRequest(
                decision="MODIFIED",
                reviewer_name="Ops Lead Ravi",
                modified_dispatches=[
                    DispatchOverride(dispatch_id=first_disp.dispatch_id, quantity=999999)
                ],
            ),
        )
    assert stock_exc.value.status_code == 409

    # Valid modification succeeds
    ok_mod = main.submit_plan_decision(
        plan.id,
        PlanDecisionRequest(
            decision="MODIFIED",
            reviewer_name="Ops Lead Ravi",
            operator_notes="Reduced medical kit dispatch to conserve stock.",
            modified_dispatches=[
                DispatchOverride(dispatch_id=first_disp.dispatch_id, quantity=2)
            ],
        ),
    )
    mod_plan = next(p for p in ok_mod.action_plans if p.id == plan.id)
    assert mod_plan.status == "MODIFIED"
    assert mod_plan.proposed_dispatches[0].quantity == 2

    # Missing plan returns 404
    with pytest.raises(HTTPException) as missing_exc:
        main.submit_plan_decision(
            "PLAN-DOES-NOT-EXIST",
            PlanDecisionRequest(decision="APPROVED", reviewer_name="Ops Lead Ravi"),
        )
    assert missing_exc.value.status_code == 404


def test_stage2d_submit_sos_and_update_road_affects_next_coordination(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_DB_PATH", tmp_path / "local_db.json")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Validation error on invalid SOS payload
    with pytest.raises(ValidationError):
        CreateSOSRequest(
            caller_name="A", location_name="B", people_count=0, raw_message="hi"
        )

    # Valid SOS is triaged by Agent 2 and saved as PENDING
    sos_dash = main.create_simulated_sos_request(
        CreateSOSRequest(
            caller_name="Nurse Ananya",
            location_name="River East Primary School Rooftop",
            people_count=12,
            raw_message="Urgent insulin and oxygen needed for stranded seniors.",
        )
    )
    new_sos = sos_dash.requests[0]
    assert new_sos.id == "SOS-107"
    assert new_sos.category == "MEDICAL"
    assert new_sos.priority == "P1"
    assert new_sos.status == "PENDING"
    assert new_sos.raw_message.startswith("[SIMULATED SOS]")

    # Unknown road ID -> 404
    with pytest.raises(HTTPException) as bad_road_exc:
        main.update_simulated_road_condition(
            "RD-999", RoadConditionUpdate(condition="BLOCKED")
        )
    assert bad_road_exc.value.status_code == 404

    # Block RD-07 and flood RD-11 -> River East becomes ROAD_CUT_OFF in next coordination cycle
    main.update_simulated_road_condition(
        "RD-07",
        RoadConditionUpdate(condition="BLOCKED", hazard_note="Downed power lines"),
    )
    main.update_simulated_road_condition(
        "RD-11",
        RoadConditionUpdate(condition="FLOODED", hazard_note="Water over road"),
    )

    run_after_road = main.run_coordination()
    river_east_disp = next(
        d
        for d in run_after_road.plan.proposed_dispatches
        if d.request_id == "SOS-107"
    )
    assert river_east_disp.route_status == "ROAD_CUT_OFF"

    # Reset simulation restores clean state
    reset_res = main.reset_simulation()
    assert len(reset_res.requests) == 6
