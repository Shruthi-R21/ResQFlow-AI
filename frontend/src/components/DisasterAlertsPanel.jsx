import { Flame, MapPin, Radio } from "lucide-react";

const SEVERITY_CONFIG = {
  CRITICAL: { badge: "badge-critical", border: "critical-border" },
  HIGH: { badge: "badge-high", border: "high-border" },
  MEDIUM: { badge: "badge-medium", border: "medium-border" },
  LOW: { badge: "badge-ok", border: "" },
};

export default function DisasterAlertsPanel({ disasters }) {
  return (
    <section className="panel" aria-label="Disaster alerts">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <Flame size={18} color="#f87171" />
          <h2 className="panel-title">Disaster Alerts ({disasters.length})</h2>
        </div>
        <span className="sim-tag">SIMULATED DEMO DATA</span>
      </div>

      <div className="item-list">
        {disasters.map((alert) => {
          const cfg = SEVERITY_CONFIG[alert.severity] || SEVERITY_CONFIG.MEDIUM;
          return (
            <article key={alert.id} className={`item-card ${cfg.border}`}>
              <div className="item-top">
                <div>
                  <div className="item-title">{alert.title}</div>
                  <div className="item-meta">
                    <span>
                      <MapPin size={12} style={{ verticalAlign: "middle" }} />{" "}
                      {alert.zone} ({alert.lat.toFixed(3)}, {alert.lng.toFixed(3)})
                    </span>
                    <span>Radius: {alert.radius_km} km</span>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "0.35rem", flexShrink: 0 }}>
                  <span className={`badge ${cfg.badge}`}>{alert.severity}</span>
                  <span className="badge badge-neutral">
                    <Radio size={10} />
                    {alert.status}
                  </span>
                </div>
              </div>
              <p className="item-desc">{alert.summary}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
