"""Agent 1: Disaster Monitoring Agent — evaluates simulated disaster and hazard feeds."""

import json
from datetime import datetime, timezone
from typing import Callable, List, Literal, Optional

from pydantic import BaseModel, Field

from gemini_client import generate_structured_with_fallback
from models import AgentLogEntry

SEVERITY_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}


class ZoneAssessment(BaseModel):
    zone: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    primary_hazard: str
    escalation_risk: str
    is_simulated: bool = True


class DisasterMonitorAIOutput(BaseModel):
    """Structured schema expected from Gemini (or deterministic fallback)."""

    overall_threat_level: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    affected_zones: List[str] = Field(default_factory=list)
    critical_zones: List[str] = Field(default_factory=list)
    zone_assessments: List[ZoneAssessment] = Field(default_factory=list)
    situation_brief: str
    reasoning_points: List[str] = Field(default_factory=list)


class DisasterMonitorReport(DisasterMonitorAIOutput):
    """Validated report passed downstream to Agents 2, 4, and 5."""

    cycle_id: str
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    safety_disclaimer: str = (
        "Simulated situational assessment only — does not verify real-world "
        "conditions or execute real-world emergency actions."
    )
    is_simulated: bool = True


def _deterministic_disaster_analysis(
    disasters: list[dict], road_segments: list[dict]
) -> DisasterMonitorAIOutput:
    """Rule-based fallback analysis of simulated disasters and road hazards."""
    active = [d for d in disasters if d.get("status") != "CONTAINED"]
    target_list = active if active else disasters

    sorted_disasters = sorted(
        target_list,
        key=lambda d: SEVERITY_RANK.get(d.get("severity", "LOW"), 1),
        reverse=True,
    )

    if not sorted_disasters:
        return DisasterMonitorAIOutput(
            overall_threat_level="LOW",
            affected_zones=[],
            critical_zones=[],
            zone_assessments=[],
            situation_brief="No active simulated disasters detected.",
            reasoning_points=["All simulated disaster feeds report normal or contained status."],
        )

    highest_sev = sorted_disasters[0].get("severity", "MEDIUM")
    affected_zones = []
    critical_zones = []
    assessments: List[ZoneAssessment] = []

    for d in sorted_disasters:
        zone = d.get("zone", "Unknown Zone")
        sev = d.get("severity", "MEDIUM")
        if zone not in affected_zones:
            affected_zones.append(zone)
        if sev in {"CRITICAL", "HIGH"} and zone not in critical_zones:
            critical_zones.append(zone)
        assessments.append(
            ZoneAssessment(
                zone=zone,
                severity=sev,
                primary_hazard=f"{d.get('title', 'Hazard')} ({d.get('type', 'UNKNOWN')})",
                escalation_risk=(
                    "Immediate impact on access/life-safety"
                    if sev == "CRITICAL"
                    else "Elevated operational disruption"
                    if sev == "HIGH"
                    else "Monitor for deterioration"
                ),
                is_simulated=True,
            )
        )

    blocked_count = sum(
        1 for r in road_segments if r.get("condition") in {"BLOCKED", "FLOODED"}
    )
    congested_count = sum(1 for r in road_segments if r.get("condition") == "CONGESTED")

    reasoning = [
        f"Evaluated {len(sorted_disasters)} active simulated disaster alert(s); highest severity is {highest_sev}.",
        f"Identified {len(critical_zones)} high-priority zone(s): {', '.join(critical_zones) or 'None'}.",
        f"Correlated {blocked_count} impassable (FLOODED/BLOCKED) and {congested_count} CONGESTED simulated road segments.",
    ]

    brief = (
        f"[SIMULATED] Overall threat is {highest_sev} across {len(affected_zones)} zone(s). "
        f"Primary focus: {sorted_disasters[0].get('title')} in {sorted_disasters[0].get('zone')}."
    )

    return DisasterMonitorAIOutput(
        overall_threat_level=highest_sev,
        affected_zones=affected_zones,
        critical_zones=critical_zones,
        zone_assessments=assessments,
        situation_brief=brief,
        reasoning_points=reasoning,
    )


def run_disaster_monitoring_agent(
    *,
    disasters: list[dict],
    road_segments: list[dict],
    cycle_id: str,
    raw_caller: Optional[Callable] = None,
) -> tuple[DisasterMonitorReport, AgentLogEntry]:
    """Run Agent 1 and return its structured report plus an explainable activity log."""
    system_instruction = (
        "You are the Disaster Monitoring Agent in a simulated disaster response platform. "
        "Analyze ONLY the provided simulated alerts and road hazard counts. "
        "Never claim real-world verification or real-world emergency dispatch."
    )
    prompt = (
        "Summarize active threat levels, affected zones, critical zones, and concise reasoning.\n"
        f"Simulated Disasters: {json.dumps(disasters)}\n"
        f"Simulated Road Hazards Summary: "
        f"{json.dumps([{'name': r.get('name'), 'condition': r.get('condition')} for r in road_segments])}"
    )

    result = generate_structured_with_fallback(
        prompt=prompt,
        system_instruction=system_instruction,
        response_schema=DisasterMonitorAIOutput,
        fallback_fn=lambda: _deterministic_disaster_analysis(disasters, road_segments),
        raw_caller=raw_caller,
    )

    # Guardrail: keep simulated flags intact and preserve known active zones if AI omitted them
    known_zones = [d.get("zone", "") for d in disasters if d.get("zone")]
    ai_data = result.data
    if known_zones and not ai_data.affected_zones:
        ai_data.affected_zones = list(dict.fromkeys(known_zones))

    report = DisasterMonitorReport(
        **ai_data.model_dump(),
        cycle_id=cycle_id,
        execution_mode=result.execution_mode,
        is_simulated=True,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reasoning = list(report.reasoning_points)
    if result.fallback_reason:
        reasoning.append(f"Mode note: {result.fallback_reason}")

    log = AgentLogEntry(
        id=f"LOG-{cycle_id}-A1",
        cycle_id=cycle_id,
        agent_order=1,
        agent_name="Disaster Monitoring Agent",
        execution_mode=result.execution_mode,
        input_summary=(
            f"{len(disasters)} simulated disaster feed(s), {len(road_segments)} simulated road segments"
        ),
        decision_summary=report.situation_brief,
        reasoning_points=reasoning,
        handoff_target="Emergency Request Agent",
        latency_ms=result.latency_ms,
        timestamp=now_iso,
        is_simulated=True,
    )
    return report, log
