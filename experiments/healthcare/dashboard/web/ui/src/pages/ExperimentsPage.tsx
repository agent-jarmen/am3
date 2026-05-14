import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiGet, type ExperimentSummaryRow } from "../api/client";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard } from "../components/Skeleton";
import { primaryScore, primaryScoreLabel } from "../lib/metrics";

function formatMetric(value: string | number | null | undefined, fallback = "-") {
  return value === null || value === undefined || value === "" ? fallback : String(value);
}

export default function ExperimentsPage() {
  const [rows, setRows] = useState<ExperimentSummaryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await apiGet<ExperimentSummaryRow[]>("/experiments");
        if (!cancelled) {
          setRows(data);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setRows(null);
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader
          title="Experiments"
          description="Choose one experiment, then drill into arms and runs."
        />
        <div className="error-panel" role="alert">Could not load experiments: {error}</div>
      </div>
    );
  }

  if (!rows) {
    return (
      <div className="animate-fade-in">
        <PageHeader
          title="Experiments"
          description="Choose one experiment, then drill into arms and runs."
        />
        <div className="grid-3">
          <SkeletonCard lines={5} />
          <SkeletonCard lines={5} />
          <SkeletonCard lines={5} />
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Experiments"
        description="Start here: select an experiment, inspect its arms, then open the exact run or answer rows you need."
      />

      {rows.length === 0 ? (
        <Card>
          <p>No experiment runs are loaded yet. Import result JSON into Postgres first.</p>
        </Card>
      ) : (
        <div className="grid-3">
          {rows.map((row) => (
            <Link
              key={row.experiment}
              to={`/experiments/${encodeURIComponent(row.experiment)}`}
              className="experiment-card-link"
            >
              <Card glow>
                <CardHeader title={row.experiment} />
                <div className="experiment-card-metrics">
                  <div>
                    <span className="metric-label">Runs</span>
                    <strong>{row.runs}</strong>
                  </div>
                  <div>
                    <span className="metric-label">Arms</span>
                    <strong>{row.arms}</strong>
                  </div>
                  <div>
                    <span className="metric-label">Tasks</span>
                    <strong>{row.tasks}</strong>
                  </div>
                </div>
                <div className="experiment-card-footer">
                  <span>{row.answers} answer rows</span>
                  <span>
                    {row.answers > 0
                      ? `avg ${primaryScoreLabel(row.experiment).toLowerCase()} ${formatMetric(primaryScore(row))}`
                      : `avg F1 ${formatMetric(row.avg_f1)}`}
                  </span>
                </div>
                {row.retrieval_rows > 0 ? (
                  <p className="muted" style={{ marginTop: "var(--space-3)" }}>
                    Retrieval rows: {row.retrieval_rows} · precision {formatMetric(row.avg_precision)} · recall {formatMetric(row.avg_recall)}
                  </p>
                ) : null}
                <p className="muted" style={{ marginTop: "var(--space-4)" }}>
                  Latest import: {row.latest_imported_at?.slice(0, 19) ?? "-"}
                </p>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
