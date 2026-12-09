import { Navigation, Route, Truck } from "lucide-react";

const VEHICLE_STATUS = {
  EN_ROUTE: "badge-medium",
  DELIVERING: "badge-ok",
  STANDBY: "badge-neutral",
};

export default function VehicleTrackingPanel({ vehicles }) {
  return (
    <section className="panel" aria-label="Vehicle tracking overview">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <Truck size={18} color="#38bdf8" />
          <h2 className="panel-title">
            Vehicle &amp; Route Tracking ({vehicles.length})
          </h2>
        </div>
        <span className="sim-tag">SIMULATED POSITIONS &amp; ROUTES</span>
      </div>

      <div className="item-list">
        {vehicles.map((veh) => {
          const statusCls = VEHICLE_STATUS[veh.status] || "badge-neutral";
          return (
            <article key={veh.id} className="item-card">
              <div className="item-top">
                <div>
                  <div className="item-title">
                    {veh.callsign} · {veh.vehicle_type.replace("_", " ")}
                  </div>
                  <div className="item-meta">
                    <span>Base: {veh.depot_name}</span>
                    <span>Zone: {veh.assigned_zone}</span>
                    <span>
                      <Navigation size={11} style={{ verticalAlign: "middle" }} />{" "}
                      Sim GPS: {veh.lat.toFixed(4)}, {veh.lng.toFixed(4)}
                    </span>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "0.35rem", flexShrink: 0 }}>
                  <span className={`badge ${statusCls}`}>{veh.status}</span>
                  {veh.eta_minutes > 0 && (
                    <span className="badge badge-neutral">
                      ETA {veh.eta_minutes}m
                    </span>
                  )}
                </div>
              </div>

              <div className="item-desc">
                <strong>Cargo:</strong> {veh.cargo_summary}
              </div>
              <div className="item-meta" style={{ color: "#bae6fd" }}>
                <span>
                  <Route size={12} style={{ verticalAlign: "middle" }} />{" "}
                  {veh.planned_route}
                </span>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
