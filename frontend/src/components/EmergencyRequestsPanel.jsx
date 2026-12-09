import { useState } from "react";
import { LifeBuoy, MapPin, PlusCircle, Users } from "lucide-react";

const PRIORITY_BADGE = {
  P1: { cls: "badge-critical", border: "critical-border", label: "P1 CRITICAL" },
  P2: { cls: "badge-high", border: "high-border", label: "P2 HIGH" },
  P3: { cls: "badge-medium", border: "medium-border", label: "P3 MEDIUM" },
  P4: { cls: "badge-neutral", border: "", label: "P4 LOW" },
};

const STATUS_BADGE = {
  PENDING: "badge-high",
  DISPATCHED: "badge-medium",
  RESOLVED: "badge-ok",
};

const PRESET_LOCATIONS = [
  "River East Primary School Rooftop",
  "Harbor Dockyard Shelter B",
  "South Ward Relief Clinic",
  "Central Civic Hall",
  "West Canal Apartments",
  "North Ridge Community Gym",
];

export default function EmergencyRequestsPanel({
  requests,
  onSubmitSOS,
  submittingSOS,
}) {
  const [filter, setFilter] = useState("ALL");
  const [showForm, setShowForm] = useState(false);
  const [callerName, setCallerName] = useState("");
  const [locationName, setLocationName] = useState(PRESET_LOCATIONS[0]);
  const [peopleCount, setPeopleCount] = useState(8);
  const [rawMessage, setRawMessage] = useState("");
  const [formErr, setFormErr] = useState(null);

  const filtered = requests.filter((req) => {
    if (filter === "ALL") return true;
    if (filter === "P1") return req.priority === "P1";
    if (filter === "PENDING") return req.status === "PENDING";
    return true;
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormErr(null);
    try {
      await onSubmitSOS({
        caller_name: callerName.trim(),
        location_name: locationName,
        people_count: Number(peopleCount) || 1,
        raw_message: rawMessage.trim(),
      });
      setCallerName("");
      setRawMessage("");
      setShowForm(false);
    } catch (err) {
      setFormErr(err.message);
    }
  };

  return (
    <section className="panel" aria-label="Emergency requests">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <LifeBuoy size={18} color="#fbbf24" />
          <h2 className="panel-title">
            Emergency SOS Requests ({filtered.length})
          </h2>
        </div>
        <div style={{ display: "flex", gap: "0.45rem", alignItems: "center" }}>
          <button
            type="button"
            className="btn"
            style={{ padding: "0.3rem 0.65rem", fontSize: "0.75rem" }}
            onClick={() => setShowForm((v) => !v)}
          >
            <PlusCircle size={14} />
            {showForm ? "Close Form" : "Simulate New SOS"}
          </button>
          <span className="sim-tag">SIMULATED DEMO DATA</span>
        </div>
      </div>

      {showForm && (
        <form className="sos-form" onSubmit={handleSubmit}>
          <div className="hitl-inputs">
            <input
              type="text"
              required
              minLength={2}
              className="text-input"
              placeholder="Caller name (simulated)"
              value={callerName}
              onChange={(e) => setCallerName(e.target.value)}
            />
            <select
              className="text-input"
              value={locationName}
              onChange={(e) => setLocationName(e.target.value)}
            >
              {PRESET_LOCATIONS.map((loc) => (
                <option key={loc} value={loc}>
                  {loc}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              max={5000}
              required
              className="mini-input"
              style={{ width: "90px" }}
              value={peopleCount}
              onChange={(e) => setPeopleCount(e.target.value)}
              title="People needing aid"
            />
          </div>
          <input
            type="text"
            required
            minLength={5}
            className="text-input"
            placeholder="Describe simulated SOS (e.g., Need urgent insulin and clean water for 8 seniors)"
            value={rawMessage}
            onChange={(e) => setRawMessage(e.target.value)}
          />
          {formErr && (
            <div className="banner-error" style={{ padding: "0.5rem 0.75rem" }}>
              {formErr}
            </div>
          )}
          <div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submittingSOS}
            >
              {submittingSOS
                ? "Triaging via Agent 2..."
                : "Submit Simulated SOS (Agent 2 Triage)"}
            </button>
          </div>
        </form>
      )}

      <div className="filter-row">
        {[
          { key: "ALL", label: "All Requests" },
          { key: "P1", label: "P1 Critical Only" },
          { key: "PENDING", label: "Pending Only" },
        ].map((item) => (
          <button
            key={item.key}
            type="button"
            className={`filter-btn ${filter === item.key ? "active" : ""}`}
            onClick={() => setFilter(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="item-list">
        {filtered.map((req) => {
          const pCfg = PRIORITY_BADGE[req.priority] || PRIORITY_BADGE.P4;
          const sCls = STATUS_BADGE[req.status] || "badge-neutral";
          return (
            <article key={req.id} className={`item-card ${pCfg.border}`}>
              <div className="item-top">
                <div>
                  <div className="item-title">
                    {req.id} · {req.location_name}
                  </div>
                  <div className="item-meta">
                    <span>Caller: {req.caller_name}</span>
                    <span>
                      <Users size={12} style={{ verticalAlign: "middle" }} />{" "}
                      {req.people_count} people
                    </span>
                    <span>
                      <MapPin size={12} style={{ verticalAlign: "middle" }} />{" "}
                      {req.category}
                    </span>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "0.35rem", flexShrink: 0 }}>
                  <span className={`badge ${pCfg.cls}`}>{pCfg.label}</span>
                  <span className={`badge ${sCls}`}>{req.status}</span>
                </div>
              </div>
              <p className="item-desc">{req.raw_message}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
