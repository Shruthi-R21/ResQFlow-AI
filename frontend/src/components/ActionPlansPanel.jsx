import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Edit3,
  Route,
  XCircle,
} from "lucide-react";

const PLAN_STATUS_BADGE = {
  PENDING_APPROVAL: "badge-high",
  APPROVED: "badge-ok",
  MODIFIED: "badge-medium",
  REJECTED: "badge-critical",
};

const ROUTE_STATUS_BADGE = {
  ELIGIBLE_SIMULATED_UNVERIFIED: "badge-ok",
  CONGESTED_SIMULATED_UNVERIFIED: "badge-high",
  ROAD_CUT_OFF: "badge-critical",
  SAFE_SIMULATED: "badge-ok",
  CONGESTED_SIMULATED: "badge-high",
  WATER_ASSET_SIMULATED: "badge-medium",
};

export default function ActionPlansPanel({ plans, onDecision, busyPlanId }) {
  const [reviewerNames, setReviewerNames] = useState({});
  const [notesByPlan, setNotesByPlan] = useState({});
  const [editedQty, setEditedQty] = useState({});
  const [localErr, setLocalErr] = useState({});

  const orderedPlans = [...plans].reverse();

  const getQty = (planId, disp) => {
    const key = `${planId}:${disp.dispatch_id}`;
    return editedQty[key] !== undefined ? editedQty[key] : disp.quantity;
  };

  const handleQtyChange = (planId, dispatchId, rawValue) => {
    const parsed = Math.max(0, Number.parseInt(rawValue || "0", 10) || 0);
    setEditedQty((prev) => ({
      ...prev,
      [`${planId}:${dispatchId}`]: parsed,
    }));
  };

  const submitDecision = async (plan, decision) => {
    const reviewer = (reviewerNames[plan.id] ?? "Commander Priya").trim();
    const notes = (notesByPlan[plan.id] ?? "").trim();

    if (reviewer.length < 2) {
      setLocalErr((prev) => ({
        ...prev,
        [plan.id]: "Enter a human operator name (at least 2 characters).",
      }));
      return;
    }

    setLocalErr((prev) => ({ ...prev, [plan.id]: null }));

    const payload = {
      decision,
      reviewer_name: reviewer,
      operator_notes: notes,
    };

    if (decision === "MODIFIED") {
      payload.modified_dispatches = plan.proposed_dispatches.map((disp) => ({
        dispatch_id: disp.dispatch_id,
        quantity: getQty(plan.id, disp),
      }));
    }

    try {
      await onDecision(plan.id, payload);
    } catch (err) {
      setLocalErr((prev) => ({ ...prev, [plan.id]: err.message }));
    }
  };

  return (
    <section className="panel" aria-label="Action plans and human approval">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <ClipboardCheck size={18} color="#fbbf24" />
          <h2 className="panel-title">
            Central Coordination Plans &amp; Human Approval ({plans.length})
          </h2>
        </div>
        <span className="sim-tag">SIMULATED DEMO DATA · HITL REQUIRED</span>
      </div>

      {orderedPlans.length === 0 ? (
        <div className="item-card">
          <p className="item-desc">
            No action plans generated yet. Click{" "}
            <strong>Run 5-Agent Coordination</strong> in the top bar to
            generate a simulated relief plan for human review.
          </p>
        </div>
      ) : (
        <div className="item-list">
          {orderedPlans.map((plan) => {
            const statusCls =
              PLAN_STATUS_BADGE[plan.status] || "badge-neutral";
            const isPending = plan.status === "PENDING_APPROVAL";
            const isBusy = busyPlanId === plan.id;

            return (
              <article
                key={plan.id}
                className={`item-card ${isPending ? "high-border" : ""}`}
              >
                <div className="item-top">
                  <div>
                    <div className="item-title">
                      {plan.id} · Cycle {plan.cycle_id}
                    </div>
                    <div className="item-meta">
                      <span>Mode: {plan.execution_mode}</span>
                      <span>
                        Confidence: {Math.round(plan.confidence_score * 100)}%
                      </span>
                      <span>Created: {plan.created_at}</span>
                    </div>
                  </div>
                  <span className={`badge ${statusCls}`}>{plan.status}</span>
                </div>

                <p className="item-desc">
                  <strong>Summary:</strong> {plan.summary}
                </p>
                <p className="item-meta">{plan.rationale}</p>

                <div className="safety-note">
                  <AlertTriangle size={13} />
                  <span>{plan.safety_disclaimer}</span>
                </div>

                {plan.shortage_warnings?.length > 0 && (
                  <div className="warning-list">
                    {plan.shortage_warnings.map((w, idx) => (
                      <div key={idx} className="warning-line">
                        • {w}
                      </div>
                    ))}
                  </div>
                )}

                {plan.proposed_dispatches?.length > 0 && (
                  <div className="dispatch-list">
                    {plan.proposed_dispatches.map((disp) => {
                      const rCls =
                        ROUTE_STATUS_BADGE[disp.route_status] ||
                        "badge-neutral";
                      const qtyVal = getQty(plan.id, disp);

                      return (
                        <div key={disp.dispatch_id} className="dispatch-row">
                          <div className="item-top">
                            <div>
                              <div className="dispatch-title">
                                {disp.dispatch_id} · {disp.request_id} →{" "}
                                {disp.location_name}
                              </div>
                              <div className="item-meta">
                                <span>
                                  Supply: {disp.item_name} ({disp.depot_name})
                                </span>
                                <span>Vehicle: {disp.vehicle_callsign}</span>
                                <span>
                                  {disp.distance_km} km · ETA {disp.eta_minutes}m
                                </span>
                              </div>
                            </div>

                            <div className="qty-box">
                              <span className={`badge ${rCls}`}>
                                {disp.route_status}
                              </span>
                              {isPending ? (
                                <label className="qty-input-wrap">
                                  <span>Qty:</span>
                                  <input
                                    type="number"
                                    min="0"
                                    className="mini-input"
                                    value={qtyVal}
                                    onChange={(e) =>
                                      handleQtyChange(
                                        plan.id,
                                        disp.dispatch_id,
                                        e.target.value
                                      )
                                    }
                                    disabled={isBusy}
                                  />
                                  <span>{disp.unit}</span>
                                </label>
                              ) : (
                                <span className="badge badge-neutral">
                                  {disp.quantity} {disp.unit}
                                </span>
                              )}
                            </div>
                          </div>

                          <div
                            className="item-meta"
                            style={{ color: "#bae6fd", marginTop: "0.25rem" }}
                          >
                            <span>
                              <Route
                                size={12}
                                style={{ verticalAlign: "middle" }}
                              />{" "}
                              {disp.route_summary}
                            </span>
                            <span>Provenance: {disp.data_provenance}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {localErr[plan.id] && (
                  <div className="banner-error" style={{ padding: "0.6rem 0.8rem" }}>
                    {localErr[plan.id]}
                  </div>
                )}

                {isPending ? (
                  <div className="hitl-controls">
                    <div className="hitl-inputs">
                      <input
                        type="text"
                        className="text-input"
                        placeholder="Human Operator Name"
                        value={reviewerNames[plan.id] ?? "Commander Priya"}
                        onChange={(e) =>
                          setReviewerNames((prev) => ({
                            ...prev,
                            [plan.id]: e.target.value,
                          }))
                        }
                        disabled={isBusy}
                      />
                      <input
                        type="text"
                        className="text-input"
                        placeholder="Operator approval/modification/rejection notes..."
                        value={notesByPlan[plan.id] ?? ""}
                        onChange={(e) =>
                          setNotesByPlan((prev) => ({
                            ...prev,
                            [plan.id]: e.target.value,
                          }))
                        }
                        disabled={isBusy}
                      />
                    </div>
                    <div className="hitl-buttons">
                      <button
                        type="button"
                        className="btn btn-approve"
                        disabled={isBusy}
                        onClick={() => submitDecision(plan, "APPROVED")}
                      >
                        <CheckCircle2 size={15} />
                        Approve Plan
                      </button>
                      <button
                        type="button"
                        className="btn btn-modify"
                        disabled={isBusy}
                        onClick={() => submitDecision(plan, "MODIFIED")}
                      >
                        <Edit3 size={15} />
                        Modify &amp; Approve
                      </button>
                      <button
                        type="button"
                        className="btn btn-reject"
                        disabled={isBusy}
                        onClick={() => submitDecision(plan, "REJECTED")}
                      >
                        <XCircle size={15} />
                        Reject Plan
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="item-meta" style={{ borderTop: "1px dashed var(--border-subtle)", paddingTop: "0.45rem" }}>
                    <span>
                      <strong>Reviewed by:</strong> {plan.reviewed_by}
                    </span>
                    <span>
                      <strong>At:</strong> {plan.reviewed_at}
                    </span>
                    {plan.operator_notes && (
                      <span>
                        <strong>Notes:</strong> {plan.operator_notes}
                      </span>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
