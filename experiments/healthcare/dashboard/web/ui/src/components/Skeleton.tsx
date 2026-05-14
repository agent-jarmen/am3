interface SkeletonProps {
  width?: string;
  height?: string;
  circle?: boolean;
  className?: string;
  style?: React.CSSProperties;
}

export function Skeleton({ width = "100%", height = "1rem", circle = false, className = "", style }: SkeletonProps) {
  return (
    <div
      className={`skeleton ${className}`}
      style={{
        width,
        height,
        borderRadius: circle ? "50%" : "var(--radius-sm)",
        ...style,
      }}
    />
  );
}

export function SkeletonStatCard() {
  return (
    <div className="stat-card">
      <Skeleton width="60%" height="0.75rem" style={{ marginBottom: "var(--space-2)" } as React.CSSProperties} />
      <Skeleton width="40%" height="2rem" />
      <Skeleton width="80%" height="0.8rem" style={{ marginTop: "var(--space-3)" } as React.CSSProperties} />
    </div>
  );
}

export function SkeletonTable({ rows = 5, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div className="data-table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            {Array.from({ length: cols }).map((_, i) => (
              <th key={i} className="no-sort">
                <Skeleton width={`${60 + Math.random() * 40}%`} height="0.7rem" />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: rows }).map((_, ri) => (
            <tr key={ri}>
              {Array.from({ length: cols }).map((_, ci) => (
                <td key={ci}>
                  <Skeleton width={`${40 + Math.random() * 60}%`} height="0.8125rem" />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SkeletonCard({ header = true, lines = 4 }: { header?: boolean; lines?: number }) {
  return (
    <div className="card">
      {header ? (
        <div className="card-header">
          <Skeleton width="30%" height="1rem" />
        </div>
      ) : null}
      <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
        {Array.from({ length: lines }).map((_, i) => (
          <Skeleton key={i} width={`${60 + Math.random() * 40}%`} height="0.875rem" />
        ))}
      </div>
    </div>
  );
}
