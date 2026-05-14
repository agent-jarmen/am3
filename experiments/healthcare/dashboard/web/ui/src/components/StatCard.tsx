interface StatCardProps {
  label: string;
  value: string | number;
  meta?: string;
  accent?: boolean;
}

export function StatCard({ label, value, meta, accent = false }: StatCardProps) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className={`stat-value ${accent ? "accent" : ""}`}>{value}</div>
      {meta ? <div className="stat-meta">{meta}</div> : null}
    </div>
  );
}
