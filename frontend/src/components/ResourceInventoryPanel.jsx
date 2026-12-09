import { useState } from "react";
import { Boxes } from "lucide-react";

export default function ResourceInventoryPanel({ resources }) {
  const [category, setCategory] = useState("ALL");

  const filtered = resources.filter(
    (item) => category === "ALL" || item.item_type === category
  );

  return (
    <section className="panel" aria-label="Resource inventory">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <Boxes size={18} color="#34d399" />
          <h2 className="panel-title">Resource Inventory Summary</h2>
        </div>
        <span className="sim-tag">SIMULATED DEMO DATA</span>
      </div>

      <div className="filter-row">
        {["ALL", "FOOD", "WATER", "MEDICAL"].map((cat) => (
          <button
            key={cat}
            type="button"
            className={`filter-btn ${category === cat ? "active" : ""}`}
            onClick={() => setCategory(cat)}
          >
            {cat === "ALL" ? "All Supplies" : cat}
          </button>
        ))}
      </div>

      <div className="item-list">
        {filtered.map((item) => {
          const isLow = item.quantity_available < item.min_threshold;
          const totalCapacity = Math.max(
            item.quantity_available + item.quantity_reserved,
            item.min_threshold * 2,
            1
          );
          const fillPct = Math.min(
            100,
            Math.round((item.quantity_available / totalCapacity) * 100)
          );

          return (
            <article
              key={item.id}
              className={`item-card ${isLow ? "critical-border" : ""}`}
            >
              <div className="item-top">
                <div>
                  <div className="item-title">{item.item_name}</div>
                  <div className="item-meta">
                    <span>Depot: {item.depot_name}</span>
                    <span>Type: {item.item_type}</span>
                  </div>
                </div>
                {isLow ? (
                  <span className="badge badge-critical">LOW STOCK</span>
                ) : (
                  <span className="badge badge-ok">SUFFICIENT</span>
                )}
              </div>

              <div className="progress-track">
                <div
                  className="progress-fill"
                  style={{
                    width: `${fillPct}%`,
                    backgroundColor: isLow ? "#ef4444" : "#10b981",
                  }}
                />
              </div>

              <div className="resource-numbers">
                <span>
                  Available:{" "}
                  <strong>
                    {item.quantity_available.toLocaleString()} {item.unit}
                  </strong>
                </span>
                <span>
                  Reserved: {item.quantity_reserved.toLocaleString()} {item.unit} ·
                  Min: {item.min_threshold.toLocaleString()}
                </span>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
