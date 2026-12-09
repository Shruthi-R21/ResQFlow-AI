import {
  AlertTriangle,
  BellRing,
  PackageOpen,
  Truck,
  Users,
} from "lucide-react";

export default function StatsGrid({ stats }) {
  if (!stats) return null;

  const cards = [
    {
      label: "Active Disaster Alerts",
      value: stats.active_disasters,
      sub: `${stats.critical_disasters} Critical · Simulated`,
      icon: AlertTriangle,
      color: "#ef4444",
      bg: "rgba(239, 68, 68, 0.15)",
    },
    {
      label: "Pending SOS Requests",
      value: stats.pending_requests,
      sub: `${stats.p1_requests} Priority P1 · Simulated`,
      icon: BellRing,
      color: "#f59e0b",
      bg: "rgba(245, 158, 11, 0.15)",
    },
    {
      label: "People Needing Aid",
      value: stats.total_people_needing_aid,
      sub: "Across active requests · Simulated",
      icon: Users,
      color: "#38bdf8",
      bg: "rgba(56, 189, 248, 0.15)",
    },
    {
      label: "Low-Stock Alerts",
      value: stats.low_stock_alerts,
      sub: "Below depot safety threshold",
      icon: PackageOpen,
      color: "#fb7185",
      bg: "rgba(251, 113, 133, 0.15)",
    },
    {
      label: "Active Rescue Vehicles",
      value: `${stats.active_vehicles}/${stats.total_vehicles}`,
      sub: "En route or delivering · Simulated",
      icon: Truck,
      color: "#10b981",
      bg: "rgba(16, 185, 129, 0.15)",
    },
  ];

  return (
    <section className="stats-grid" aria-label="Overview statistics">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div key={card.label} className="stat-card">
            <div className="stat-header">
              <span>{card.label}</span>
              <div
                className="stat-icon-box"
                style={{ backgroundColor: card.bg, color: card.color }}
              >
                <Icon size={16} />
              </div>
            </div>
            <div className="stat-value">{card.value}</div>
            <div className="stat-sub">{card.sub}</div>
          </div>
        );
      })}
    </section>
  );
}
