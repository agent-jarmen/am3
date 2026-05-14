import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ApiError,
  apiGet,
  type ExperimentArmRunRow,
  type ExperimentArmSummaryRow,
} from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard, SkeletonTable } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { decimal, exp3MetricNotes, integer, milliseconds, percent, primaryScore, toNumber } from "../lib/metrics";

const NO_ARM_SEGMENT = "__no_arm__";

function decodeSegment(value: string | undefined) {
  return decodeURIComponent(value ?? "");
}

function armFromSegment(segment: string) {
  return segment === NO_ARM_SEGMENT ? "" : segment;
}

function armLabel(value: string | null | undefined) {
  return value && value.length > 0 ? value : "(no arm)";
}

function shortRunId(runId: string) {
  return runId.replace(/^exp\d+_[^_]+_/, "").slice(0, 22);
}

export default function ExperimentArmDetailPage() {
  const params = useParams();
  const experiment = decodeSegment(params.experiment);
  const armSegment = decodeSegment(params.arm);
  const contextArm = armFromSegment(armSegment);

  const [arms, setArms] = useState<ExperimentArmSummaryRow[] | null>(null);
  const [runs, setRuns] = useState<ExperimentArmRunRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const experimentParam = encodeURIComponent(experiment);
        const armParam = encodeURIComponent(armSegment || NO_ARM_SEGMENT);
        const [armRows, runRows] = await Promise.all([
          apiGet<ExperimentArmSummaryRow[]>(`/experiments/${experimentParam}/arms`),
          apiGet<ExperimentArmRunRow[]>(`/experiments/${experimentParam}/arms/${armParam}/runs`),
        ]);
        if (!cancelled) {
          setArms(armRows);
          setRuns(runRows);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setArms(null);
          setRuns(null);
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [armSegment, experiment]);

  const selectedArm = useMemo(() => {
    if (!arms) return null;
    return arms.find((row) => (row.context_arm ?? "") === contextArm) ?? null;
  }, [arms, contextArm]);

  const totals = useMemo(() => {
    if (!runs) return null;
    const tasks = runs.reduce((sum, run) => sum + (run.n_tasks || 0), 0);
    const answers = runs.reduce((sum, run) => sum + (run.answers || 0), 0);
    const focusValues = runs
      .map((run) => toNumber(primaryScore(run)))
      .filter((value): value is number => value !== null && Number.isFinite(value));
    const avgFocus = focusValues.length
      ? (focusValues.reduce((sum, value) => sum + value, 0) / focusValues.length).toFixed(4)
      : "-";
    return { tasks, answers, avgFocus };
  }, [runs]);

  const chartData = useMemo(() => {
    if (!runs) return [];
    return [...runs].reverse().map((run) => ({
      run: shortRunId(run.run_id),
      run_id: run.run_id,
      answers: run.answers,
      avg_focus: toNumber(primaryScore(run)),
      avg_future_recall: toNumber(run.avg_future_recall),
      avg_history_recall: toNumber(run.avg_history_recall),
      avg_grounded_rate: toNumber(run.avg_grounded_rate),
      avg_unsupported_rate: toNumber(run.avg_unsupported_rate),
      avg_tokens: toNumber(run.avg_tokens),
      avg_latency_ms: toNumber(run.avg_latency_ms),
    }));
  }, [runs]);

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title={armLabel(contextArm)} description={`Arm dashboard for ${experiment}.`} />
        <div className="error-panel" role="alert">Could not load arm: {error}</div>
      </div>
    );
  }

  if (!arms || !runs || !totals) {
    return (
      <div className="animate-fade-in">
        <PageHeader title={armLabel(contextArm)} description={`Arm dashboard for ${experiment}.`} />
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
        <SkeletonTable rows={6} cols={8} />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <div className="breadcrumb-row">
        <Link to="/experiments">Experiments</Link>
        <span>/</span>
        <Link to={`/experiments/${encodeURIComponent(experiment)}`}>{experiment}</Link>
        <span>/</span>
        <span>{armLabel(contextArm)}</span>
      </div>

      <PageHeader
        title={armLabel(contextArm)}
        description={`Experiment-scoped arm dashboard for ${experiment}. Use this page to compare runs inside this one arm, then open answers for a run when a row looks interesting.`}
      />

      <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
        <StatCard label="Runs In Arm" value={runs.length} accent />
        <StatCard label="Task Rows" value={totals.tasks} />
        <StatCard label="Answer Rows" value={totals.answers} />
        <StatCard label="Avg Score" value={decimal(primaryScore(selectedArm ?? {}) ?? totals.avgFocus)} />
      </div>

      <div className="grid-4" style={{ marginBottom: "var(--space-6)" }}>
        <StatCard label="Future Recall" value={percent(selectedArm?.avg_future_recall)} />
        <StatCard label="History Recall" value={percent(selectedArm?.avg_history_recall)} />
        <StatCard label="Grounded Evidence" value={percent(selectedArm?.avg_grounded_rate)} />
        <StatCard label="Unsupported Evidence" value={percent(selectedArm?.avg_unsupported_rate)} />
      </div>

      <div className="metric-note-panel" style={{ marginBottom: "var(--space-6)" }}>
        <strong>Unsupported evidence is the current hallucination proxy.</strong> {exp3MetricNotes.unsupported}
      </div>

      <div className="grid-2" style={{ marginBottom: "var(--space-6)" }}>
        <Card glow>
          <CardHeader title="Focus By Run" />
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 58 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="run"
                  interval={0}
                  angle={-28}
                  textAnchor="end"
                  height={70}
                  tick={{ fontSize: 10, fill: "#9b99a3" }}
                />
                <YAxis tick={{ fontSize: 11, fill: "#9b99a3" }} domain={[0, 1]} />
                <Tooltip />
                <Legend />
                <Bar dataKey="avg_focus" name="Avg focus" fill="#c87941" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_grounded_rate" name="Grounded" fill="#4ecdc4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_unsupported_rate" name="Unsupported" fill="#f87171" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Cost Proxy: Tokens And Latency" />
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 18, left: 8, bottom: 58 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="run"
                  interval={0}
                  angle={-28}
                  textAnchor="end"
                  height={70}
                  tick={{ fontSize: 10, fill: "#9b99a3" }}
                />
                <YAxis yAxisId="tokens" tick={{ fontSize: 11, fill: "#9b99a3" }} />
                <YAxis
                  yAxisId="latency"
                  orientation="right"
                  tick={{ fontSize: 11, fill: "#9b99a3" }}
                />
                <Tooltip />
                <Legend />
                <Line
                  yAxisId="tokens"
                  type="monotone"
                  dataKey="avg_tokens"
                  name="Avg tokens"
                  stroke="#4ecdc4"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  yAxisId="latency"
                  type="monotone"
                  dataKey="avg_latency_ms"
                  name="Avg latency ms"
                  stroke="#e8a87c"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Runs In This Arm"
          action={
            <Link
              className="button-link"
              to={`/answers?experiment=${encodeURIComponent(experiment)}&context_arm=${encodeURIComponent(contextArm)}`}
            >
              Open all arm answers
            </Link>
          }
        />
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">run_id</th>
                <th className="no-sort">answers</th>
                <th className="no-sort">avg_focus</th>
                <th className="no-sort">future</th>
                <th className="no-sort">grounded</th>
                <th className="no-sort">unsupported</th>
                <th className="no-sort">avg_tokens</th>
                <th className="no-sort">avg_latency_ms</th>
                <th className="no-sort">model</th>
                <th className="no-sort">reasoning</th>
                <th className="no-sort">imported_at</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/answers?run_id=${encodeURIComponent(run.run_id)}`}>{run.run_id}</Link>
                  </td>
                  <td className="mono">{run.answers}</td>
                  <td className="mono" style={{ color: "var(--accent-warm)", fontWeight: 700 }}>
                    {decimal(primaryScore(run))}
                  </td>
                  <td className="mono">{percent(run.avg_future_recall)}</td>
                  <td className="mono">{percent(run.avg_grounded_rate)}</td>
                  <td className="mono danger-text">{percent(run.avg_unsupported_rate)}</td>
                  <td className="mono">{integer(run.avg_tokens)}</td>
                  <td className="mono">{milliseconds(run.avg_latency_ms)}</td>
                  <td>{run.requested_model ?? run.variant ?? <span className="muted">-</span>}</td>
                  <td>{run.reasoning_effort ?? <span className="muted">-</span>}</td>
                  <td className="mono">{run.imported_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ marginTop: "var(--space-4)" }}>
          <Badge>{experiment}</Badge> arm-scoped rows only. Global arm comparisons remain under
          the sidebar's "All Arms" page.
        </p>
      </Card>
    </div>
  );
}
