import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiGet, type PoorTaskRow } from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonTable } from "../components/Skeleton";
import { decimal, exp3MetricNotes, integer, milliseconds, percent } from "../lib/metrics";

export default function PoorTasksPage() {
  const [rows, setRows] = useState<PoorTaskRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await apiGet<PoorTaskRow[]>("/poor-tasks?limit=25");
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
        <PageHeader title="Poor Tasks" description="Lowest-scoring answers for qualitative review." />
        <div className="error-panel" role="alert">Could not load poor-task queue: {error}</div>
      </div>
    );
  }
  if (!rows) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Poor Tasks" description="Lowest-scoring answers for qualitative review." />
        <Card glow>
          <CardHeader title="Review Queue" />
          <SkeletonTable rows={5} cols={12} />
        </Card>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Poor-Task Review Queue"
        description="Lowest focus-score answers. Use this queue to separate model failures, missing retrieval context, and scorer artifacts."
      />
      <div className="metric-note-panel" style={{ marginBottom: "var(--space-6)" }}>
        <strong>Unsupported evidence is not a clinical hallucination judge.</strong> {exp3MetricNotes.unsupported}
      </div>

      <Card glow>
        <CardHeader
          title="Review Queue"
          icon={
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="9" x2="12" y2="13" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
          }
        />
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">review</th>
                <th className="no-sort">focus</th>
                <th className="no-sort">task_id</th>
                <th className="no-sort">patient</th>
                <th className="no-sort">arm</th>
                <th className="no-sort">fut_recall</th>
                <th className="no-sort">grounded</th>
                <th className="no-sort">unsupported</th>
                <th className="no-sort">tokens</th>
                <th className="no-sort">latency</th>
                <th className="no-sort">parse</th>
                <th className="no-sort">finish</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.run_id}-${r.task_index}`}>
                  <td>
                    <Link to={`/answers/${encodeURIComponent(r.run_id)}/${r.task_index}`}>open</Link>
                  </td>
                  <td className="mono" style={{ color: "var(--danger)", fontWeight: 600 }}>
                    {decimal(r.exp3_focus_score)}
                  </td>
                  <td className="mono">{r.task_id}</td>
                  <td>{r.patient_id ?? <span className="muted">—</span>}</td>
                  <td>{r.context_arm ?? <span className="muted">—</span>}</td>
                  <td className="mono">{percent(r.future_issue_recall)}</td>
                  <td className="mono">{percent(r.grounded_evidence_rate)}</td>
                  <td className="mono danger-text">{percent(r.hallucination_rate)}</td>
                  <td className="mono">{integer(r.total_tokens)}</td>
                  <td className="mono">{milliseconds(r.latency_ms)}</td>
                  <td>{r.parse_ok ? <Badge variant="success">yes</Badge> : <Badge variant="danger">no</Badge>}</td>
                  <td>{r.finish_reason ?? <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
