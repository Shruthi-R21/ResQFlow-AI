import { useCallback, useEffect, useState } from "react";
import TopBar from "./components/TopBar.jsx";
import StatsGrid from "./components/StatsGrid.jsx";
import AgentStatusStrip from "./components/AgentStatusStrip.jsx";
import ActionPlansPanel from "./components/ActionPlansPanel.jsx";
import AgentActivityLogPanel from "./components/AgentActivityLogPanel.jsx";
import RoadNetworkPanel from "./components/RoadNetworkPanel.jsx";
import DisasterAlertsPanel from "./components/DisasterAlertsPanel.jsx";
import EmergencyRequestsPanel from "./components/EmergencyRequestsPanel.jsx";
import ResourceInventoryPanel from "./components/ResourceInventoryPanel.jsx";
import VehicleTrackingPanel from "./components/VehicleTrackingPanel.jsx";

async function parseErrorDetail(res, fallbackMsg) {
  try {
    const data = await res.json();
    return data.detail || fallbackMsg;
  } catch {
    return fallbackMsg;
  }
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [runningCoord, setRunningCoord] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [busyPlanId, setBusyPlanId] = useState(null);
  const [submittingSOS, setSubmittingSOS] = useState(false);
  const [updatingRoadId, setUpdatingRoadId] = useState(null);
  const [error, setError] = useState(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [healthRes, dashRes] = await Promise.all([
        fetch("/api/health"),
        fetch("/api/dashboard"),
      ]);

      if (!healthRes.ok) {
        throw new Error(`Health check failed (HTTP ${healthRes.status})`);
      }
      if (!dashRes.ok) {
        throw new Error(`Dashboard request failed (HTTP ${dashRes.status})`);
      }

      const [healthData, dashData] = await Promise.all([
        healthRes.json(),
        dashRes.json(),
      ]);

      setHealth(healthData);
      setHealthError(null);
      setDashboard(dashData);
    } catch (err) {
      setHealthError(err.message);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRunCoordination = async () => {
    setRunningCoord(true);
    setError(null);
    try {
      const res = await fetch("/api/coordination/run", { method: "POST" });
      if (!res.ok) {
        throw new Error(
          await parseErrorDetail(res, `Coordination failed (HTTP ${res.status})`)
        );
      }
      const data = await res.json();
      setDashboard(data.dashboard);
    } catch (err) {
      setError(err.message);
    } finally {
      setRunningCoord(false);
    }
  };

  const handlePlanDecision = async (planId, payload) => {
    setBusyPlanId(planId);
    try {
      const res = await fetch(`/api/plans/${planId}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(
          await parseErrorDetail(res, `Decision failed (HTTP ${res.status})`)
        );
      }
      const data = await res.json();
      setDashboard(data);
    } finally {
      setBusyPlanId(null);
    }
  };

  const handleSubmitSOS = async (payload) => {
    setSubmittingSOS(true);
    try {
      const res = await fetch("/api/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(
          await parseErrorDetail(res, `SOS submission failed (HTTP ${res.status})`)
        );
      }
      const data = await res.json();
      setDashboard(data);
    } finally {
      setSubmittingSOS(false);
    }
  };

  const handleUpdateRoad = async (roadId, condition) => {
    setUpdatingRoadId(roadId);
    setError(null);
    try {
      const res = await fetch(`/api/roads/${roadId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ condition }),
      });
      if (!res.ok) {
        throw new Error(
          await parseErrorDetail(res, `Road update failed (HTTP ${res.status})`)
        );
      }
      const data = await res.json();
      setDashboard(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setUpdatingRoadId(null);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    setError(null);
    try {
      const res = await fetch("/api/simulation/reset", { method: "POST" });
      if (!res.ok) throw new Error(`Reset failed (HTTP ${res.status})`);
      const data = await res.json();
      setDashboard(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="app-shell">
      <TopBar
        health={health}
        healthError={healthError}
        aiStatus={dashboard?.ai_status}
        loading={loading}
        runningCoord={runningCoord}
        resetting={resetting}
        onRunCoordination={handleRunCoordination}
        onRefresh={loadAll}
        onReset={handleReset}
      />

      {error && (
        <div className="banner-error" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {loading && !dashboard ? (
        <div className="panel loading-box">
          Loading simulated ResQFlow AI command center...
        </div>
      ) : dashboard ? (
        <>
          <div className="scenario-strip">
            <span>
              <strong>Active Scenario:</strong> {dashboard.scenario_name}
            </span>
            <span>
              <strong>Data Mode:</strong> {dashboard.data_classification} ·{" "}
              {dashboard.ai_status?.status_note || "Human approval required"}
            </span>
          </div>

          <StatsGrid stats={dashboard.stats} />

          <AgentStatusStrip agents={dashboard.agents} />

          <ActionPlansPanel
            plans={dashboard.action_plans || []}
            onDecision={handlePlanDecision}
            busyPlanId={busyPlanId}
          />

          <main className="main-grid">
            <div className="column-stack">
              <DisasterAlertsPanel disasters={dashboard.disasters} />
              <RoadNetworkPanel
                roadSegments={dashboard.road_segments || []}
                onUpdateRoad={handleUpdateRoad}
                updatingRoadId={updatingRoadId}
              />
              <VehicleTrackingPanel vehicles={dashboard.vehicles} />
            </div>
            <div className="column-stack">
              <EmergencyRequestsPanel
                requests={dashboard.requests}
                onSubmitSOS={handleSubmitSOS}
                submittingSOS={submittingSOS}
              />
              <ResourceInventoryPanel resources={dashboard.resources} />
              <AgentActivityLogPanel logs={dashboard.agent_logs || []} />
            </div>
          </main>
        </>
      ) : null}
    </div>
  );
}
