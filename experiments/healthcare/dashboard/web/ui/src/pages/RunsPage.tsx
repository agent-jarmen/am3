import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, apiGet, type RunRow } from "../api/client";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonTable } from "../components/Skeleton";

export default function RunsPage() {
  const [rows, setRows] = useState<RunRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await apiGet<RunRow[]>("/runs");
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
        <PageHeader title="All Runs" description="Cross-experiment run table. For scoped run charts, start from Experiments and choose an arm." />
        <div className="error-panel" role="alert">
          Could not load runs: {error}
        </div>
      </div>
    );
  }
  if (!rows) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="All Runs" description="Cross-experiment run table. For scoped run charts, start from Experiments and choose an arm." />
        <Card>
          <CardHeader title="Run Overview" />
          <SkeletonTable rows={6} cols={8} />
        </Card>
      </div>
    );
  }
  if (rows.length === 0) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="All Runs" description="Cross-experiment run table. For scoped run charts, start from Experiments and choose an arm." />
        <Card>
          <p>No rows in <code>experiment_runs</code>. Import CSVs with <code>load_postgres.py</code>.</p>
        </Card>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader title="All Runs" description="All loaded runs across every experiment, newest first." />

      <Card>
        <CardHeader title="Run Overview" />
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">run_id</th>
                <th className="no-sort">experiment</th>
                <th className="no-sort">variant</th>
                <th className="no-sort">context_arm</th>
                <th className="no-sort">n_tasks</th>
                <th className="no-sort">requested_model</th>
                <th className="no-sort">reasoning_effort</th>
                <th className="no-sort">imported_at</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.run_id}>
                  <td>
                    <Link to={`/answers?run_id=${encodeURIComponent(r.run_id)}`}>{r.run_id}</Link>
                  </td>
                  <td>{r.experiment}</td>
                  <td>{r.variant ?? <span className="muted">—</span>}</td>
                  <td>{r.context_arm ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.n_tasks}</td>
                  <td>{r.requested_model ?? <span className="muted">—</span>}</td>
                  <td>{r.reasoning_effort ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.imported_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
