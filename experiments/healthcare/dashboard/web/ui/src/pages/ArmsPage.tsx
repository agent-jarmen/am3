import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
} from "recharts";
import { ApiError, apiGet, type ArmSummaryRow } from "../api/client";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard, SkeletonStatCard } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { decimal, integer, milliseconds, percent, primaryScore, toNumber } from "../lib/metrics";

export default function ArmsPage() {
  const [includeSmoke, setIncludeSmoke] = useState(false);
  const [rows, setRows] = useState<ArmSummaryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const q = includeSmoke ? "?include_smoke=true" : "?include_smoke=false";
        const data = await apiGet<ArmSummaryRow[]>(`/arms/summary${q}`);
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
  }, [includeSmoke]);

  const chartData = useMemo(() => {
    if (!rows) return [];
    return rows.map((r) => ({
      arm: r.context_arm && r.context_arm.length > 0 ? r.context_arm : "(empty)",
      avg_focus: toNumber(primaryScore(r)),
      avg_grounded_rate: toNumber(r.avg_grounded_rate),
      avg_unsupported_rate: toNumber(r.avg_unsupported_rate),
      avg_f1: toNumber(r.avg_f1),
      avg_recall: toNumber(r.avg_recall),
      avg_tokens: toNumber(r.avg_tokens),
    }));
  }, [rows]);

  const totals = useMemo(() => {
    if (!rows) return null;
    const totalAnswers = rows.reduce((s, r) => s + (r.answers || 0), 0);
    const totalRetrievalRows = rows.reduce((s, r) => s + (r.retrieval_rows || 0), 0);
    const avgFocus = rows.length
      ? (rows.reduce((s, r) => s + (primaryScore(r) ? Number(primaryScore(r)) : 0), 0) / rows.length).toFixed(4)
      : "—";
    const avgF1 = rows.length
      ? (rows.reduce((s, r) => s + (r.avg_f1 ? Number(r.avg_f1) : 0), 0) / rows.length).toFixed(4)
      : "—";
    const avgTokens = rows.length
      ? (rows.reduce((s, r) => s + (r.avg_tokens ? Number(r.avg_tokens) : 0), 0) / rows.length).toFixed(1)
      : "—";
    const avgLatency = rows.length
      ? (rows.reduce((s, r) => s + (r.avg_latency_ms ? Number(r.avg_latency_ms) : 0), 0) / rows.length).toFixed(1)
      : "—";
    return { totalAnswers, totalRetrievalRows, avgFocus, avgF1, avgTokens, avgLatency };
  }, [rows]);

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="All Arms" description="Cross-experiment arm comparison. For one experiment's arms, start from Experiments and choose the experiment first." />
        <div className="error-panel" role="alert">Could not load arm summary: {error}</div>
      </div>
    );
  }
  if (!rows) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="All Arms" description="Cross-experiment arm comparison. For one experiment's arms, start from Experiments and choose the experiment first." />
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
        </div>
        <SkeletonCard header lines={3} />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="All Arms"
        description="This page aggregates arms across every loaded experiment. To avoid mixing experiments, open an experiment first and drill into its arm dashboard."
      />

      {totals ? (
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <StatCard label="Total Answers" value={totals.totalAnswers} />
          <StatCard label="Retrieval Rows" value={totals.totalRetrievalRows} />
          <StatCard label="Avg Focus" value={totals.avgFocus} accent />
          <StatCard label="Avg Retrieval F1" value={totals.avgF1} />
        </div>
      ) : (
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
        </div>
      )}

      <Card glow style={{ marginBottom: "var(--space-6)" }}>
        <CardHeader
          title="Cross-Experiment Focus Score by Arm"
          action={<Link className="button-link" to="/experiments">Choose one experiment</Link>}
          icon={
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 20V10" />
              <path d="M12 20V4" />
              <path d="M6 20v-6" />
            </svg>
          }
        />
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 48 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey="arm"
                interval={0}
                angle={-28}
                textAnchor="end"
                height={60}
                tick={{ fontSize: 11, fill: "#9b99a3" }}
                axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "#9b99a3" }}
                axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
              />
              <Tooltip
                contentStyle={{
                  background: "#16161f",
                  border: "1px solid rgba(255,255,255,0.08)",
                  borderRadius: "10px",
                  color: "#ece9e4",
                }}
              />
              <Legend />
              <Bar dataKey="avg_focus" name="Avg focus" fill="#c87941" radius={[4, 4, 0, 0]} />
              <Bar dataKey="avg_f1" name="Retrieval F1" fill="#45b7d1" radius={[4, 4, 0, 0]} />
              <Bar dataKey="avg_recall" name="Retrieval recall" fill="#4ecdc4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="avg_grounded_rate" name="Grounded" fill="#4ecdc4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="avg_unsupported_rate" name="Unsupported" fill="#f87171" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Arm Details"
          action={
            <label
              style={{
                display: "inline-flex",
                gap: "0.5rem",
                alignItems: "center",
                fontSize: "0.8125rem",
                color: "var(--text-secondary)",
                cursor: "pointer",
              }}
            >
              <input
                type="checkbox"
                checked={includeSmoke}
                onChange={(ev) => setIncludeSmoke(ev.target.checked)}
                style={{ accentColor: "var(--accent-primary)" }}
              />
              Include smoke rows
            </label>
          }
        />
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">context_arm</th>
                <th className="no-sort">answers</th>
                <th className="no-sort">retrieval_rows</th>
                <th className="no-sort">avg_focus</th>
                <th className="no-sort">precision</th>
                <th className="no-sort">recall</th>
                <th className="no-sort">f1</th>
                <th className="no-sort">grounded</th>
                <th className="no-sort">unsupported</th>
                <th className="no-sort">avg_tokens</th>
                <th className="no-sort">retrieval_latency_ms</th>
                <th className="no-sort">avg_cost</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={`${r.context_arm ?? "null"}-${i}`}>
                  <td>{r.context_arm ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.answers}</td>
                  <td className="mono">{r.retrieval_rows}</td>
                  <td className="mono" style={{ color: "var(--accent-warm)", fontWeight: 600 }}>
                    {decimal(primaryScore(r))}
                  </td>
                  <td className="mono">{decimal(r.avg_precision)}</td>
                  <td className="mono">{decimal(r.avg_recall)}</td>
                  <td className="mono">{decimal(r.avg_f1)}</td>
                  <td className="mono">{percent(r.avg_grounded_rate)}</td>
                  <td className="mono danger-text">{percent(r.avg_unsupported_rate)}</td>
                  <td className="mono">{integer(r.avg_tokens)}</td>
                  <td className="mono">{milliseconds(r.avg_retrieval_latency_ms)}</td>
                  <td className="mono">{r.avg_cost ?? <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
