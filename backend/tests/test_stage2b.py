"""Unit tests for Stage 2B: Gemini client fallback, Agent 1, and Agent 2."""

import json
import sys
from pathlib import Path

from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.disaster_monitor import run_disaster_monitoring_agent  # noqa: E402
from agents.emergency_request import (  # noqa: E402
    run_emergency_request_agent,
    triage_new_sos_request,
)
from gemini_client import generate_structured_with_fallback  # noqa: E402
from sim_data import get_initial_simulation_state  # noqa: E402


class _DemoSchema(BaseModel):
    label: str
    score: int


def test_gemini_client_uses_rule_based_fallback_when_key_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    res = generate_structured_with_fallback(
        prompt="test",
        system_instruction="test",
        response_schema=_DemoSchema,
        fallback_fn=lambda: _DemoSchema(label="fallback", score=42),
    )

    assert res.execution_mode == "RULE_BASED_FALLBACK"
    assert res.data.label == "fallback"
    assert res.data.score == 42
    assert "not configured" in (res.fallback_reason or "").lower()


def test_gemini_client_validates_live_response_and_sanitizes_errors(monkeypatch):
    fake_secret = "AIzaFakeSecretKey1234567890"
    monkeypatch.setenv("GEMINI_API_KEY", fake_secret)

    # 1. Valid structured JSON succeeds in LIVE_GEMINI mode
    live_res = generate_structured_with_fallback(
        prompt="test",
        system_instruction="test",
        response_schema=_DemoSchema,
        fallback_fn=lambda: _DemoSchema(label="fallback", score=1),
        raw_caller=lambda *args: json.dumps({"label": "live_ok", "score": 99}),
    )
    assert live_res.execution_mode == "LIVE_GEMINI"
    assert live_res.data.label == "live_ok"
    assert live_res.data.score == 99

    # 2. Invalid schema from AI triggers fallback cleanly
    invalid_res = generate_structured_with_fallback(
        prompt="test",
        system_instruction="test",
        response_schema=_DemoSchema,
        fallback_fn=lambda: _DemoSchema(label="safe_fallback", score=10),
        raw_caller=lambda *args: json.dumps({"label": "missing_score"}),
    )
    assert invalid_res.execution_mode == "RULE_BASED_FALLBACK"
    assert invalid_res.data.label == "safe_fallback"

    # 3. Exception containing API key never leaks secret in fallback_reason
    def _failing_caller(*args):
        raise RuntimeError(f"Upstream rejected key {fake_secret}")

    err_res = generate_structured_with_fallback(
        prompt="test",
        system_instruction="test",
        response_schema=_DemoSchema,
        fallback_fn=lambda: _DemoSchema(label="safe_fallback", score=10),
        raw_caller=_failing_caller,
    )
    assert err_res.execution_mode == "RULE_BASED_FALLBACK"
    assert fake_secret not in (err_res.fallback_reason or "")


def test_agent1_disaster_monitor_fallback_and_handoff(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = get_initial_simulation_state()

    report, log = run_disaster_monitoring_agent(
        disasters=state["disasters"],
        road_segments=state["road_segments"],
        cycle_id="CYC-TEST1",
    )

    assert report.execution_mode == "RULE_BASED_FALLBACK"
    assert report.overall_threat_level == "CRITICAL"
    assert "River East District" in report.critical_zones
    assert report.is_simulated is True
    assert "does not verify real-world conditions" in report.safety_disclaimer.lower()

    assert log.agent_order == 1
    assert log.agent_name == "Disaster Monitoring Agent"
    assert log.handoff_target == "Emergency Request Agent"
    assert len(log.reasoning_points) >= 3


def test_agent2_emergency_request_prioritizes_using_agent1_context(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    state = get_initial_simulation_state()

    disaster_report, _ = run_disaster_monitoring_agent(
        disasters=state["disasters"],
        road_segments=state["road_segments"],
        cycle_id="CYC-TEST2",
    )
    batch, log = run_emergency_request_agent(
        requests=state["requests"],
        disaster_report=disaster_report,
        cycle_id="CYC-TEST2",
    )

    assert batch.execution_mode == "RULE_BASED_FALLBACK"
    # Only PENDING requests (4 out of 6 in initial sim data) are queued
    assert len(batch.prioritized_requests) == 4
    assert batch.prioritized_requests[0].request_id == "SOS-101"
    assert batch.prioritized_requests[0].priority == "P1"
    assert batch.prioritized_requests[0].needed_item_type == "MEDICAL"
    assert batch.is_simulated is True

    assert log.agent_order == 2
    assert log.handoff_target == "Resource Management Agent"


def test_agent2_triage_new_sos_request_fallback_and_live_mock(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    req_med, mode_fb = triage_new_sos_request(
        request_id="SOS-999",
        caller_name="Test Caller",
        location_name="East Clinic",
        people_count=10,
        raw_message="Urgent! Elderly patients need insulin and oxygen immediately.",
    )
    assert mode_fb == "RULE_BASED_FALLBACK"
    assert req_med.category == "MEDICAL"
    assert req_med.priority == "P1"
    assert req_med.status == "PENDING"
    assert req_med.raw_message.startswith("[SIMULATED SOS]")

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaMockedKeyForUnitTestingOnly123")
    req_live, mode_live = triage_new_sos_request(
        request_id="SOS-1000",
        caller_name="Test Caller 2",
        location_name="North Hall",
        people_count=5,
        raw_message="Need blankets for 5 people.",
        raw_caller=lambda *args: json.dumps(
            {
                "category": "SHELTER",
                "priority": "P4",
                "urgency_reason": "Non-critical overnight shelter comfort supplies.",
            }
        ),
    )
    assert mode_live == "LIVE_GEMINI"
    assert req_live.category == "SHELTER"
    assert req_live.priority == "P4"
