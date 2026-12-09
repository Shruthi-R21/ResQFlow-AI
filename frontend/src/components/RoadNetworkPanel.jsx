import { Map } from "lucide-react";

const ROAD_BADGE = {
  CLEAR: "badge-ok",
  CONGESTED: "badge-high",
  FLOODED: "badge-critical",
  BLOCKED: "badge-critical",
};

export default function RoadNetworkPanel({
  roadSegments,
  onUpdateRoad,
  updatingRoadId,
}) {
  return (
    <section className="panel" aria-label="Simulated road network">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <Map size={18} color="#38bdf8" />
          <h2 className="panel-title">
            Simulated Road Network ({roadSegments.length})
          </h2>
        </div>
        <span className="sim-tag">SIMULATED &amp; UNVERIFIED ROADS</span>
      </div>

      <div className="log-scroll">
        {roadSegments.map((seg) => {
          const cls = ROAD_BADGE[seg.condition] || "badge-neutral";
          const isBusy = updatingRoadId === seg.id;
          return (
            <article key={seg.id} className="item-card">
              <div className="item-top">
                <div>
                  <div className="item-title">
                    {seg.id} · {seg.name}
                  </div>
                  <div className="item-meta">
                    <span>
                      {seg.from_node} ↔ {seg.to_node}
                    </span>
                    <span>
                      {seg.distance_km} km ({seg.base_minutes}m base)
                    </span>
                    <span>Source: {seg.data_source}</span>
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                  <span className={`badge ${cls}`}>{seg.condition}</span>
                  <select
                    aria-label={`Condition for ${seg.name}`}
                    className="mini-select"
                    value={seg.condition}
                    disabled={isBusy}
                    onChange={(e) => onUpdateRoad(seg.id, e.target.value)}
                  >
                    <option value="CLEAR">CLEAR</option>
                    <option value="CONGESTED">CONGESTED</option>
                    <option value="FLOODED">FLOODED</option>
                    <option value="BLOCKED">BLOCKED</option>
                  </select>
                </div>
              </div>
              <p className="item-meta">{seg.hazard_note}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
