import { ScrollText } from "lucide-react";

const MODE_BADGE = {
  LIVE_GEMINI: "badge-ok",
  RULE_BASED_FALLBACK: "badge-medium",
  OPERATOR_DECISION: "badge-high",
};

export default function AgentActivityLogPanel({ logs }) {
  const ordered = [...logs].reverse();

  return (
    <section className="panel" aria-label="Agent activity logs">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <ScrollText size={18} color="#a5b4fc" />
          <h2 className="panel-title">
            Agent Activity &amp; Decision Log ({logs.length})
          </h2>
        </div>
        <span className="sim-tag">SIMULATED DEMO DATA</span>
      </div>

      {ordered.length === 0 ? (
        <div className="item-card">
          <p className="item-desc">
            No coordination or operator logs recorded yet. Run 5-Agent
            Coordination, submit a simulated SOS, or toggle a road condition.
          </p>
        </div>
      ) : (
        <div className="log-scroll">
          {ordered.map((entry) => {
            const cls = MODE_BADGE[entry.execution_mode] || "badge-neutral";
            return (
              <article key={entry.id} className="item-card">
                <div className="item-top">
                  <div>
                    <div className="item-title">
                      {entry.agent_order > 0 ? `#${entry.agent_order} · ` : ""}
                      {entry.agent_name}
                    </div>
                    <div className="item-meta">
                      <span>Cycle: {entry.cycle_id}</span>
                      <span>Handoff → {entry.handoff_target}</span>
                      <span>{entry.timestamp}</span>
                    </div>
                  </div>
                  <span className={`badge ${cls}`}>{entry.execution_mode}</span>
                </div>
                <p className="item-desc">{entry.decision_summary}</p>
                {entry.reasoning_points?.length > 0 && (
                  <ul className="log-bullets">
                    {entry.reasoning_points.map((pt, idx) => (
                      <li key={idx}>{pt}</li>
                    ))}
                  </ul>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
