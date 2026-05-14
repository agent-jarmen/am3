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
  type ExperimentArmSummaryRow,
  type RunRow,
} from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard, SkeletonTable } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { decimal, exp3MetricNotes, integer, milliseconds, percent, primaryScore, toNumber } from "../lib/metrics";

const NO_ARM_SEGMENT = "__no_arm__";

function armLabel(value: string | null) {
  return value && value.length > 0 ? value : "(no arm)";
}

function armPathSegment(value: string | null) {
  return encodeURIComponent(value && value.length > 0 ? value : NO_ARM_SEGMENT);
}

export default function ExperimentDetailPage() {
  const { experiment: encodedExperiment } = useParams();
  const experiment = decodeURIComponent(encodedExperiment ?? "");
  const [arms, setArms] = useState<ExperimentArmSummaryRow[] | null>(null);
  const [runs, setRuns] = useState<RunRow[] | null>(null);
  const [selectedArm, setSelectedArm] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const experimentParam = encodeURIComponent(experiment);
        const [armRows, runRows] = await Promise.all([
          apiGet<ExperimentArmSummaryRow[]>(`/experiments/${experimentParam}/arms`),
          apiGet<RunRow[]>(`/runs?experiment=${experimentParam}`),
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
  }, [experiment]);

  const filteredRuns = useMemo(() => {
    if (!runs) return null;
    if (selectedArm === null) return runs;
    return runs.filter((run) => (run.context_arm ?? "") === selectedArm);
  }, [runs, selectedArm]);

  const totals = useMemo(() => {
    if (!arms || !runs) return null;
    const answers = arms.reduce((sum, row) => sum + (row.answers || 0), 0);
    const tasks = runs.reduce((sum, row) => sum + (row.n_tasks || 0), 0);
    return {
      runs: runs.length,
      arms: arms.length,
      tasks,
      answers,
    };
  }, [arms, runs]);

  const chartData = useMemo(() => {
    if (!arms) return [];
    return arms.map((arm) => ({
      arm: armLabel(arm.context_arm),
      runs: arm.runs,
      answers: arm.answers,
      avg_focus: toNumber(primaryScore(arm)),
      avg_future_recall: toNumber(arm.avg_future_recall),
      avg_grounded_rate: toNumber(arm.avg_grounded_rate),
      avg_unsupported_rate: toNumber(arm.avg_unsupported_rate),
      avg_tokens: toNumber(arm.avg_tokens),
      avg_latency_ms: toNumber(arm.avg_latency_ms),
      avg_precision: toNumber(arm.avg_precision),
      avg_recall: toNumber(arm.avg_recall),
      avg_f1: toNumber(arm.avg_f1),
      avg_mrr: toNumber(arm.avg_mrr),
      avg_retrieval_latency_ms: toNumber(arm.avg_retrieval_latency_ms),
    }));
  }, [arms]);

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title={experiment || "Experiment"} description="Experiment arm and run drill-down." />
        <div className="error-panel" role="alert">Could not load experiment: {error}</div>
      </div>
    );
  }

  if (!arms || !runs || !filteredRuns) {
    return (
      <div className="animate-fade-in">
        <PageHeader title={experiment || "Experiment"} description="Experiment arm and run drill-down." />
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
        <SkeletonTable rows={6} cols={7} />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title={experiment}
        description="Experiment-scoped view. Read arms left-to-right as a quality/cost tradeoff, then open answers when a metric looks suspicious."
      />

      {experiment === "exp3_previsit_focus" ? (
        <div className="metric-note-panel" style={{ marginBottom: "var(--space-6)" }}>
          <strong>How to read Exp 3:</strong> focus is a composite retrieval-conditioned answer score.
          “Unsupported evidence” is the current hallucination proxy: lexical non-grounding of the model's
          supporting evidence, not a physician or LLM-judge hallucination label.
        </div>
      ) : (
        <div className="metric-note-panel" style={{ marginBottom: "var(--space-6)" }}>
          <strong>Retrieval experiment:</strong> Exp 1 and Exp 2 do not have LLM answer rows.
          Read precision, recall, F1, MRR, and retrieval latency from task-result rows.
        </div>
      )}

      {totals ? (
        <div className="grid-4" style={{ marginBottom: "var(--space-8)" }}>
          <StatCard label="Runs" value={totals.runs} />
          <StatCard label="Arms" value={totals.arms} accent />
          <StatCard label="Tasks" value={totals.tasks} />
          <StatCard label="Answers" value={totals.answers} />
        </div>
      ) : null}

      <Card glow style={{ marginBottom: "var(--space-6)" }}>
        <CardHeader
          title={`Arm Comparison in ${experiment}`}
          action={
            selectedArm === null ? null : (
              <button type="button" onClick={() => setSelectedArm(null)}>
                Clear arm filter
              </button>
            )
          }
        />
        <div className="grid-2" style={{ marginBottom: "var(--space-5)" }}>
          <div className="chart-wrap compact-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 54 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="arm"
                  interval={0}
                  angle={-26}
                  textAnchor="end"
                  height={64}
                  tick={{ fontSize: 11, fill: "#9b99a3" }}
                />
                <YAxis tick={{ fontSize: 11, fill: "#9b99a3" }} domain={[0, 1]} />
                <Tooltip />
                <Legend />
                <Bar dataKey="avg_focus" name="Focus" fill="#c87941" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_f1" name="Retrieval F1" fill="#45b7d1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_grounded_rate" name="Grounded" fill="#4ecdc4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_unsupported_rate" name="Unsupported" fill="#f87171" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="chart-wrap compact-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 18, left: 8, bottom: 54 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="arm"
                  interval={0}
                  angle={-26}
                  textAnchor="end"
                  height={64}
                  tick={{ fontSize: 11, fill: "#9b99a3" }}
                />
                <YAxis yAxisId="tokens" tick={{ fontSize: 11, fill: "#9b99a3" }} />
                <YAxis yAxisId="latency" orientation="right" tick={{ fontSize: 11, fill: "#9b99a3" }} />
                <Tooltip />
                <Legend />
                <Line yAxisId="tokens" type="monotone" dataKey="avg_tokens" name="Tokens" stroke="#45b7d1" strokeWidth={2} />
                <Line yAxisId="latency" type="monotone" dataKey="avg_latency_ms" name="Latency ms" stroke="#e8a87c" strokeWidth={2} />
                <Line yAxisId="latency" type="monotone" dataKey="avg_retrieval_latency_ms" name="Retrieval latency ms" stroke="#4ecdc4" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
        <details className="metric-explainer" style={{ marginBottom: "var(--space-5)" }}>
          <summary>Metric definitions</summary>
          <p><strong>Focus:</strong> {exp3MetricNotes.focus}</p>
          <p><strong>Unsupported evidence:</strong> {exp3MetricNotes.unsupported}</p>
          <p><strong>Future recall:</strong> {exp3MetricNotes.future}</p>
          <p><strong>History recall:</strong> {exp3MetricNotes.history}</p>
        </details>
        <div className="chart-wrap compact-chart" style={{ display: "none" }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 42 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis
                dataKey="arm"
                interval={0}
                angle={-24}
                textAnchor="end"
                height={54}
                tick={{ fontSize: 11, fill: "#9b99a3" }}
              />
              <YAxis tick={{ fontSize: 11, fill: "#9b99a3" }} />
              <Tooltip />
              <Bar dataKey="answers" name="Answer rows" fill="#4ecdc4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="runs" name="Runs" fill="#c87941" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="arm-card-grid">
          {arms.map((arm) => {
            const value = arm.context_arm ?? "";
            const active = selectedArm === value;
            const armPath = `/experiments/${encodeURIComponent(experiment)}/arms/${armPathSegment(arm.context_arm)}`;
            const answersPath = `/answers?experiment=${encodeURIComponent(experiment)}&context_arm=${encodeURIComponent(value)}`;
            return (
              <div
                key={value || "no-arm"}
                className={`arm-drill-card ${active ? "active" : ""}`}
                onClick={() => setSelectedArm(active ? null : value)}
                role="button"
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    setSelectedArm(active ? null : value);
                  }
                }}
              >
                <span className="arm-drill-title">{armLabel(arm.context_arm)}</span>
                <span className="arm-drill-meta">
                  {arm.runs} run(s) · {arm.tasks} task rows · {arm.answers} answers
                </span>
                <div className="arm-score-grid">
                  {arm.answers > 0 ? (
                    <>
                      <span><strong>{decimal(primaryScore(arm))}</strong> score</span>
                      <span><strong>{percent(arm.avg_future_recall)}</strong> future</span>
                      <span><strong>{percent(arm.avg_grounded_rate)}</strong> grounded</span>
                      <span className="danger-text"><strong>{percent(arm.avg_unsupported_rate)}</strong> unsupported</span>
                    </>
                  ) : (
                    <>
                      <span><strong>{decimal(arm.avg_precision)}</strong> precision</span>
                      <span><strong>{decimal(arm.avg_recall)}</strong> recall</span>
                      <span><strong>{decimal(arm.avg_f1)}</strong> F1</span>
                      <span><strong>{milliseconds(arm.avg_retrieval_latency_ms)}</strong> latency</span>
                    </>
                  )}
                </div>
                <span className="arm-drill-score">
                  {integer(arm.avg_tokens)} tokens · {milliseconds(arm.avg_latency_ms)}
                </span>
                <div className="arm-drill-actions">
                  <Link to={armPath} onClick={(event) => event.stopPropagation()}>
                    Open arm dashboard
                  </Link>
                  <Link to={answersPath} onClick={(event) => event.stopPropagation()}>
                    Answers
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      <Card>
        <CardHeader
          title={selectedArm === null ? `Runs in ${experiment}` : `Runs in ${armLabel(selectedArm)}`}
          action={
            selectedArm === null ? null : (
              <Link
                className="button-link"
                to={`/experiments/${encodeURIComponent(experiment)}/arms/${armPathSegment(selectedArm)}`}
              >
                Open selected arm dashboard
              </Link>
            )
          }
        />
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">run_id</th>
                <th className="no-sort">arm</th>
                <th className="no-sort">variant</th>
                <th className="no-sort">tasks</th>
                <th className="no-sort">focus</th>
                <th className="no-sort">grounded</th>
                <th className="no-sort">unsupported</th>
                <th className="no-sort">model</th>
                <th className="no-sort">reasoning</th>
                <th className="no-sort">imported_at</th>
              </tr>
            </thead>
            <tbody>
              {filteredRuns.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link to={`/answers?run_id=${encodeURIComponent(run.run_id)}`}>{run.run_id}</Link>
                  </td>
                  <td>{run.context_arm ? <Badge>{run.context_arm}</Badge> : <span className="muted">-</span>}</td>
                  <td>{run.variant ?? <span className="muted">-</span>}</td>
                  <td className="mono">{run.n_tasks}</td>
                  <td className="mono">{decimal(primaryScore(arms.find((arm) => (arm.context_arm ?? "") === (run.context_arm ?? "")) ?? {}))}</td>
                  <td className="mono">{percent(arms.find((arm) => (arm.context_arm ?? "") === (run.context_arm ?? ""))?.avg_grounded_rate)}</td>
                  <td className="mono danger-text">{percent(arms.find((arm) => (arm.context_arm ?? "") === (run.context_arm ?? ""))?.avg_unsupported_rate)}</td>
                  <td>{run.requested_model ?? <span className="muted">-</span>}</td>
                  <td>{run.reasoning_effort ?? <span className="muted">-</span>}</td>
                  <td className="mono">{run.imported_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
