import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiGet, type ArmSummaryRow, type RunRow } from "../api/client";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard, SkeletonStatCard } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";

export default function DashboardPage() {
  const [runs, setRuns] = useState<RunRow[] | null>(null);
  const [arms, setArms] = useState<ArmSummaryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [runsData, armsData] = await Promise.all([
          apiGet<RunRow[]>("/runs"),
          apiGet<ArmSummaryRow[]>("/arms/summary?include_smoke=false"),
        ]);
        if (!cancelled) {
          setRuns(runsData);
          setArms(armsData);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const totalAnswers = arms?.reduce((sum, a) => sum + (a.answers || 0), 0) ?? 0;
  const avgFocus = arms?.length
    ? (arms.reduce((sum, a) => sum + (a.avg_focus ? Number(a.avg_focus) : 0), 0) / arms.length).toFixed(4)
    : "—";
  const avgLatency = arms?.length
    ? (arms.reduce((sum, a) => sum + (a.avg_latency_ms ? Number(a.avg_latency_ms) : 0), 0) / arms.length).toFixed(1)
    : "—";

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Dashboard"
        description="Overview of healthcare experiment runs, model answers, and comparative arm performance."
      />

      {error ? (
        <div className="error-panel" role="alert">
          Could not load dashboard data: {error}
        </div>
      ) : null}

      <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
        {!runs ? <SkeletonStatCard /> : (
          <StatCard
            label="Total Runs"
            value={runs.length}
            meta={`${runs.length} experiments loaded`}
          />
        )}
        {!arms ? <SkeletonStatCard /> : (
          <StatCard
            label="Total Answers"
            value={totalAnswers}
            meta={`Across ${arms.length} arms`}
            accent
          />
        )}
        {!arms ? <SkeletonStatCard /> : (
          <StatCard
            label="Avg Focus Score"
            value={avgFocus}
            meta="Mean across all arms"
          />
        )}
        {!arms ? <SkeletonStatCard /> : (
          <StatCard
            label="Avg Latency"
            value={`${avgLatency} ms`}
            meta="Mean response time"
          />
        )}
      </div>

      <div className="grid-2">
        <Card glow>
          <CardHeader
            title="Recent Runs"
            icon={
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
              </svg>
            }
          />
          {!runs ? (
            <SkeletonCard header={false} lines={4} />
          ) : runs.length === 0 ? (
            <p className="muted">No runs found.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
              {runs.slice(0, 6).map((r) => (
                <Link
                  key={r.run_id}
                  to={`/answers?run_id=${encodeURIComponent(r.run_id)}`}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "var(--space-3) var(--space-4)",
                    background: "var(--bg-elevated)",
                    borderRadius: "var(--radius-md)",
                    textDecoration: "none",
                    border: "1px solid transparent",
                    transition: "all 0.2s ease",
                  }}
                  onMouseEnter={(e) => {
                    (e.currentTarget as HTMLElement).style.borderColor = "var(--border-glow)";
                  }}
                  onMouseLeave={(e) => {
                    (e.currentTarget as HTMLElement).style.borderColor = "transparent";
                  }}
                >
                  <div>
                    <div style={{ fontSize: "0.875rem", fontWeight: 600, color: "var(--text-primary)" }}>
                      {r.run_id}
                    </div>
                    <div style={{ fontSize: "0.75rem", color: "var(--text-tertiary)", marginTop: "var(--space-1)" }}>
                      {r.experiment} · {r.context_arm ?? "no arm"} · {r.n_tasks} tasks
                    </div>
                  </div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-tertiary)", fontFamily: "var(--font-mono)" }}>
                    {r.imported_at.slice(0, 10)}
                  </div>
                </Link>
              ))}
              {runs.length > 6 && (
                <Link
                  to="/runs"
                  style={{
                    fontSize: "0.8125rem",
                    color: "var(--accent-teal)",
                    textDecoration: "none",
                    textAlign: "center",
                    paddingTop: "var(--space-2)",
                  }}
                >
                  View all {runs.length} runs →
                </Link>
              )}
            </div>
          )}
        </Card>

        <Card glow>
          <CardHeader
            title="Arm Comparison"
            icon={
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 20V10" />
                <path d="M12 20V4" />
                <path d="M6 20v-6" />
              </svg>
            }
          />
          {!arms ? (
            <SkeletonCard header={false} lines={4} />
          ) : arms.length === 0 ? (
            <p className="muted">No arm data.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
              {arms.map((a) => (
                <div
                  key={a.context_arm ?? "null"}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "var(--space-3) var(--space-4)",
                    background: "var(--bg-elevated)",
                    borderRadius: "var(--radius-md)",
                  }}
                >
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: "0.875rem", fontWeight: 600, color: "var(--text-primary)" }}>
                      {a.context_arm ?? "(empty)"}
                    </div>
                    <div style={{ fontSize: "0.75rem", color: "var(--text-tertiary)", marginTop: "var(--space-1)" }}>
                      {a.answers} answers · {a.avg_tokens ?? "—"} avg tokens
                    </div>
                  </div>
                  <div
                    style={{
                      fontSize: "1.125rem",
                      fontWeight: 700,
                      fontFamily: "var(--font-ui)",
                      color: "var(--accent-warm)",
                      textAlign: "right",
                      minWidth: "80px",
                    }}
                  >
                    {a.avg_focus ?? "—"}
                  </div>
                </div>
              ))}
              <Link
                to="/arms"
                style={{
                  fontSize: "0.8125rem",
                  color: "var(--accent-teal)",
                  textDecoration: "none",
                  textAlign: "center",
                  paddingTop: "var(--space-2)",
                }}
              >
                View full comparison →
              </Link>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
