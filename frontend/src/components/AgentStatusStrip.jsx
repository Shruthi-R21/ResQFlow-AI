import { Cpu } from "lucide-react";

const STATUS_STYLE = {
  SIMULATED_MONITORING: { label: "Simulated: Monitoring", cls: "badge-medium" },
  SIMULATED_READY: { label: "Simulated: Ready", cls: "badge-ok" },
  SIMULATED_STANDBY: { label: "Simulated: Standby", cls: "badge-neutral" },
  ACTIVE_FALLBACK: { label: "Active: Rule Fallback", cls: "badge-medium" },
  ACTIVE_GEMINI: { label: "Active: Gemini AI", cls: "badge-ok" },
  WAITING_APPROVAL: { label: "Awaiting Human Approval", cls: "badge-high" },
  COMPLETED: { label: "Cycle Complete", cls: "badge-ok" },
};

export default function AgentStatusStrip({ agents }) {
  return (
    <section className="panel" aria-label="AI agent status indicators">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <Cpu size={18} color="#818cf8" />
          <h2 className="panel-title">5 Cooperating AI Agents — Status Indicators</h2>
        </div>
        <span className="sim-tag">
          SIMULATED INDICATORS · LIVE AI REASONING IN PHASE 2
        </span>
      </div>

      <div className="agents-grid">
        {agents.map((agent) => {
          const badge = STATUS_STYLE[agent.status] || {
            label: agent.status,
            cls: "badge-neutral",
          };

          return (
            <article key={agent.id} className="agent-card">
              <div className="agent-top">
                <span className="agent-num">AGENT #{agent.order}</span>
                <span className={`badge ${badge.cls}`}>{badge.label}</span>
              </div>
              <h3 className="agent-name">{agent.name}</h3>
              <p className="agent-role">{agent.role}</p>
              <div className="agent-signal">{agent.last_signal}</div>
              <div className="agent-phase-note">{agent.mode_label}</div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
