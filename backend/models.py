"""Pydantic data models for ResQFlow AI (Phase 1 + Stage 2A extensions)."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class OverviewStats(BaseModel):
    active_disasters: int
    critical_disasters: int
    pending_requests: int
    p1_requests: int
    total_people_needing_aid: int
    low_stock_alerts: int
    active_vehicles: int
    total_vehicles: int
    agents_configured: int
    pending_approvals: int = 0
    blocked_roads: int = 0


class DisasterAlert(BaseModel):
    id: str
    title: str
    type: Literal["FLOOD", "INFRASTRUCTURE", "POWER_OUTAGE", "LANDSLIDE"]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    zone: str
    lat: float
    lng: float
    radius_km: float
    status: Literal["ACTIVE", "MONITORING", "CONTAINED"]
    summary: str
    detected_at: str
    is_simulated: bool = True


class EmergencyRequest(BaseModel):
    id: str
    caller_name: str
    location_name: str
    lat: float
    lng: float
    people_count: int = Field(ge=1)
    category: Literal["MEDICAL", "RESCUE", "FOOD_WATER", "SHELTER"]
    priority: Literal["P1", "P2", "P3", "P4"]
    raw_message: str
    status: Literal["PENDING", "DISPATCHED", "RESOLVED"]
    created_at: str
    is_simulated: bool = True


class ResourceItem(BaseModel):
    id: str
    depot_name: str
    item_type: Literal["FOOD", "WATER", "MEDICAL"]
    item_name: str
    quantity_available: int = Field(ge=0)
    quantity_reserved: int = Field(ge=0)
    unit: str
    min_threshold: int = Field(ge=0)
    updated_at: str
    is_simulated: bool = True


class VehicleUnit(BaseModel):
    id: str
    callsign: str
    vehicle_type: Literal["AMBULANCE", "SUPPLY_TRUCK", "RESCUE_BOAT", "WATER_TANKER", "RECON_DRONE"]
    depot_name: str
    assigned_zone: str
    planned_route: str
    lat: float
    lng: float
    status: Literal["EN_ROUTE", "DELIVERING", "STANDBY"]
    cargo_summary: str
    eta_minutes: int = Field(ge=0)
    is_simulated: bool = True


class AgentStatus(BaseModel):
    id: str
    order: int
    name: str
    role: str
    status: Literal[
        "SIMULATED_MONITORING",
        "SIMULATED_READY",
        "SIMULATED_STANDBY",
        "ACTIVE_FALLBACK",
        "ACTIVE_GEMINI",
        "COMPLETED",
        "WAITING_APPROVAL",
    ]
    is_ai_active: bool = False
    mode_label: str = "Simulated Status Indicator (AI reasoning in Phase 2)"
    last_signal: str


class RoadSegment(BaseModel):
    id: str
    name: str
    from_node: str
    to_node: str
    distance_km: float = Field(gt=0)
    base_minutes: int = Field(ge=1)
    condition: Literal["CLEAR", "CONGESTED", "FLOODED", "BLOCKED"]
    hazard_note: str
    data_source: Literal["SIMULATED_SENSOR", "OPERATOR_UPDATED"] = "SIMULATED_SENSOR"
    verified_by_human: bool = False
    updated_at: str
    is_simulated: bool = True


class ProposedDispatch(BaseModel):
    dispatch_id: str
    request_id: str
    location_name: str
    item_id: str
    item_name: str
    depot_name: str
    quantity: int = Field(ge=0)
    unit: str
    vehicle_callsign: str
    route_nodes: List[str] = Field(default_factory=list)
    road_segment_ids: List[str] = Field(default_factory=list)
    distance_km: float = Field(default=0.0, ge=0.0)
    route_summary: str
    eta_minutes: int = Field(ge=0)
    route_status: Literal[
        "ELIGIBLE_SIMULATED_UNVERIFIED",
        "CONGESTED_SIMULATED_UNVERIFIED",
        "ROAD_CUT_OFF",
        "SAFE_SIMULATED",
        "CONGESTED_SIMULATED",
        "WATER_ASSET_SIMULATED",
    ]
    data_provenance: str = "SIMULATED_UNVERIFIED_ROAD_NETWORK"


class ActionPlan(BaseModel):
    id: str
    cycle_id: str
    summary: str
    rationale: str
    conflict_resolutions: List[str] = Field(default_factory=list)
    proposed_dispatches: List[ProposedDispatch] = Field(default_factory=list)
    shortage_warnings: List[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)
    status: Literal["PENDING_APPROVAL", "APPROVED", "MODIFIED", "REJECTED"] = "PENDING_APPROVAL"
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"] = "RULE_BASED_FALLBACK"
    safety_disclaimer: str = (
        "Simulated decision-support recommendation only. Does not perform real-world "
        "emergency dispatch or guarantee real-world route safety."
    )
    operator_notes: str = ""
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str
    is_simulated: bool = True


class AgentLogEntry(BaseModel):
    id: str
    cycle_id: str
    agent_order: int = Field(ge=0)
    agent_name: str
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK", "OPERATOR_DECISION"]
    input_summary: str
    decision_summary: str
    reasoning_points: List[str] = Field(default_factory=list)
    handoff_target: str
    latency_ms: int = Field(ge=0)
    timestamp: str
    is_simulated: bool = True


class AIStatusSummary(BaseModel):
    gemini_configured: bool
    active_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    model_name: str
    status_note: str


class CreateSOSRequest(BaseModel):
    caller_name: str = Field(min_length=2, max_length=120)
    location_name: str = Field(min_length=2, max_length=160)
    people_count: int = Field(ge=1, le=5000)
    raw_message: str = Field(min_length=5, max_length=800)
    lat: float = 13.0800
    lng: float = 80.2650


class RoadConditionUpdate(BaseModel):
    condition: Literal["CLEAR", "CONGESTED", "FLOODED", "BLOCKED"]
    hazard_note: Optional[str] = Field(default=None, max_length=240)
    verified_by_human: bool = False


class DispatchOverride(BaseModel):
    dispatch_id: str = Field(min_length=1)
    quantity: int = Field(ge=0)


class PlanDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "MODIFIED", "REJECTED"]
    reviewer_name: str = Field(min_length=2, max_length=100)
    operator_notes: str = Field(default="", max_length=500)
    modified_dispatches: Optional[List[DispatchOverride]] = None


class DashboardResponse(BaseModel):
    data_classification: str = "SIMULATED DEMO DATA"
    scenario_name: str
    last_updated: str
    storage_mode: str
    stats: OverviewStats
    disasters: List[DisasterAlert]
    requests: List[EmergencyRequest]
    resources: List[ResourceItem]
    vehicles: List[VehicleUnit]
    agents: List[AgentStatus]
    road_segments: List[RoadSegment] = Field(default_factory=list)
    action_plans: List[ActionPlan] = Field(default_factory=list)
    agent_logs: List[AgentLogEntry] = Field(default_factory=list)
    ai_status: Optional[AIStatusSummary] = None


class CoordinationRunResponse(BaseModel):
    plan: ActionPlan
    dashboard: DashboardResponse
