import {
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  FlaskConical,
} from "lucide-react";

export default function TopBar({
  health,
  healthError,
  aiStatus,
  loading,
  runningCoord,
  resetting,
  onRunCoordination,
  onRefresh,
  onReset,
}) {
  const isOnline = Boolean(health && health.status === "ok");

  return (
    <header className="topbar">
      <div className="brand-group">
        <div className="brand-icon" aria-hidden="true">
          <ShieldAlert size={22} />
        </div>
        <div>
          <div className="brand-title-row">
            <h1 className="brand-title">ResQFlow AI</h1>
            <span className="sim-banner-pill">
              <FlaskConical size={13} />
              SIMULATED DEMO DATA
            </span>
          </div>
          <p className="brand-subtitle">
            Disaster Response &amp; Relief Command Center — 5 Cooperating Agents
            + Human Approval
          </p>
        </div>
      </div>

      <div className="topbar-controls">
        <div
          className={`status-pill ${isOnline ? "online" : "offline"}`}
          title={healthError || "FastAPI /api/health check"}
        >
          <span className="dot" />
          {isOnline
            ? `API Connected (Phase ${health.phase} · ${health.storage_mode})`
            : "API Offline"}
        </div>

        {aiStatus && (
          <div className="status-pill" title={aiStatus.status_note}>
            AI Mode: {aiStatus.active_mode}
          </div>
        )}

        <button
          type="button"
          className="btn btn-primary"
          onClick={onRunCoordination}
          disabled={loading || runningCoord || resetting || !isOnline}
        >
          <Play size={15} />
          {runningCoord ? "Coordinating 5 Agents..." : "Run 5-Agent Coordination"}
        </button>

        <button
          type="button"
          className="btn"
          onClick={onRefresh}
          disabled={loading || runningCoord || resetting}
        >
          <RefreshCw size={15} />
          Refresh
        </button>

        <button
          type="button"
          className="btn btn-warning"
          onClick={onReset}
          disabled={loading || runningCoord || resetting}
        >
          <RotateCcw size={15} />
          {resetting ? "Resetting..." : "Reset Demo Data"}
        </button>
      </div>
    </header>
  );
}
