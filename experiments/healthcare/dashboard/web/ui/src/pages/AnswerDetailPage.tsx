import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  apiGet,
  type AnswerDetail,
  type AnswerReviewBundle,
  type SourceChartBundle,
  type SourceChartSectionRow,
  type TaskByArmRow,
} from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { JsonBlock } from "../components/JsonBlock";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard, SkeletonStatCard } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { decimal, exp3MetricNotes, milliseconds, percent, primaryScore } from "../lib/metrics";

export default function AnswerDetailPage() {
  const { runId, taskIndex } = useParams();
  const [row, setRow] = useState<AnswerDetail | null>(null);
  const [review, setReview] = useState<AnswerReviewBundle | null>(null);
  const [sourceChart, setSourceChart] = useState<SourceChartBundle | null>(null);
  const [byArm, setByArm] = useState<TaskByArmRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [auditTab, setAuditTab] = useState<"sourceChart" | "chart" | "rawChart" | "groundTruth" | "context" | "prompt">(
    "sourceChart",
  );
  const [activeTab, setActiveTab] = useState<"parsed" | "score" | "usage">("parsed");

  useEffect(() => {
    if (!runId || taskIndex === undefined) return;
    let cancelled = false;
    (async () => {
      try {
        const idx = Number(taskIndex);
        if (Number.isNaN(idx)) throw new Error("invalid task_index");
        const reviewBundle = await apiGet<AnswerReviewBundle>(
          `/answers/review?run_id=${encodeURIComponent(runId)}&task_index=${idx}`,
        );
        if (cancelled) return;
        setReview(reviewBundle);
        setRow(reviewBundle.answer);
        setError(null);
        if (reviewBundle.answer.patient_id) {
          try {
            const source = await apiGet<SourceChartBundle>(
              `/source-chart/${encodeURIComponent(reviewBundle.answer.patient_id)}`,
            );
            if (!cancelled) setSourceChart(source);
          } catch {
            if (!cancelled) setSourceChart(null);
          }
        } else {
          setSourceChart(null);
        }
        try {
          const arms = await apiGet<TaskByArmRow[]>(
            `/tasks/${encodeURIComponent(reviewBundle.answer.task_id)}/by-arm`,
          );
          if (!cancelled) setByArm(arms);
        } catch {
          if (!cancelled) setByArm([]);
        }
      } catch (e) {
        if (!cancelled) {
          setRow(null);
          setByArm(null);
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [runId, taskIndex]);

  if (!runId || taskIndex === undefined) {
    return <p className="muted">Missing route parameters.</p>;
  }
  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Answer Detail" />
        <div className="error-panel" role="alert">Could not load answer: {error}</div>
      </div>
    );
  }
  if (!row) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Answer Detail" />
        <div className="grid-4" style={{ marginBottom: "var(--space-6)" }}>
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
          <SkeletonStatCard />
        </div>
        <div className="grid-2" style={{ marginBottom: "var(--space-6)" }}>
          <SkeletonCard header lines={6} />
          <SkeletonCard header lines={6} />
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Answer Detail"
        description={`Task ${row.task_id} · Patient ${row.patient_id ?? "—"} · Arm ${row.context_arm ?? "—"}`}
      />

      <p style={{ marginBottom: "var(--space-5)" }}>
        <Link
          to="/answers"
          style={{ color: "var(--accent-teal)", textDecoration: "none", fontSize: "0.875rem", fontWeight: 500 }}
        >
          ← Back to answers
        </Link>
      </p>

      <div className="grid-4" style={{ marginBottom: "var(--space-6)" }}>
        <StatCard label={row.exp4_diagnostic_score !== null ? "Diagnostic Score" : "Focus Score"} value={decimal(primaryScore(row))} accent />
        <StatCard label="Future Recall" value={percent(row.future_issue_recall)} />
        <StatCard label="Grounded Evidence" value={percent(row.grounded_evidence_rate)} />
        <StatCard label="Unsupported Evidence" value={percent(row.hallucination_rate)} />
      </div>

      <div className="metric-note-panel" style={{ marginBottom: "var(--space-6)" }}>
        <strong>Metric caveat:</strong> {exp3MetricNotes.unsupported} The answer detail page keeps
        the raw `score_json` below so suspicious rows can be audited instead of blindly trusted.
      </div>

      <Card style={{ marginBottom: "var(--space-6)" }}>
        <CardHeader
          title="Chart / Gold Key / Context Review"
          action={
            review?.context_status === "exact_context_available" ? (
              <Badge variant="success">exact context saved</Badge>
            ) : (
              <Badge variant="warning">exact context unavailable</Badge>
            )
          }
        />
        <p className="muted" style={{ marginTop: 0 }}>
          Task file: {review?.task_file ?? "not found"}. Existing retrieval runs may not include the exact
          retrieved context packet because context persistence was added after those runs.
        </p>
        <div className="tab-bar">
          <button className={auditTab === "sourceChart" ? "active" : ""} onClick={() => setAuditTab("sourceChart")}>
            source_chart
          </button>
          <button className={auditTab === "chart" ? "active" : ""} onClick={() => setAuditTab("chart")}>
            chart_snapshot
          </button>
          <button className={auditTab === "rawChart" ? "active" : ""} onClick={() => setAuditTab("rawChart")}>
            full_raw_chart
          </button>
          <button className={auditTab === "groundTruth" ? "active" : ""} onClick={() => setAuditTab("groundTruth")}>
            gold_key
          </button>
          <button className={auditTab === "context" ? "active" : ""} onClick={() => setAuditTab("context")}>
            exact_context
          </button>
          <button className={auditTab === "prompt" ? "active" : ""} onClick={() => setAuditTab("prompt")}>
            prompt
          </button>
        </div>
        {auditTab === "sourceChart" && <SourceChartPanel source={sourceChart} />}
        {auditTab === "chart" && <JsonBlock value={review?.chart_snapshot ?? { status: "chart_snapshot_not_found" }} />}
        {auditTab === "rawChart" && (
          <JsonBlock
            value={
              review?.full_raw_chart_until_visit
              ?? review?.full_raw_chart_until_anchor
              ?? { status: "full_raw_chart_not_found" }
            }
          />
        )}
        {auditTab === "groundTruth" && <JsonBlock value={review?.ground_truth ?? { status: "ground_truth_not_found" }} />}
        {auditTab === "context" && (
          <JsonBlock value={review?.context_packet ?? { status: review?.context_status ?? "context_not_loaded" }} />
        )}
        {auditTab === "prompt" && <JsonBlock value={review?.prompt ?? { status: "prompt_not_persisted_for_this_run" }} />}
      </Card>

      <div className="grid-2" style={{ marginBottom: "var(--space-6)" }}>
        <Card>
          <CardHeader title="Metadata" />
          <div className="metric-row">
            <div className="metric-item">
              <span className="label">run_id</span>
              <span className="value">{row.run_id}</span>
            </div>
            <div className="metric-item">
              <span className="label">task_index</span>
              <span className="value">{row.task_index}</span>
            </div>
            <div className="metric-item">
              <span className="label">task_id</span>
              <span className="value">{row.task_id}</span>
            </div>
            <div className="metric-item">
              <span className="label">patient</span>
              <span className="value">{row.patient_id ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">snapshot</span>
              <span className="value">{row.snapshot_date ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">arm</span>
              <span className="value">{row.context_arm ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">model</span>
              <span className="value">{row.resolved_model ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">provider</span>
              <span className="value">{row.provider ?? "—"}</span>
            </div>
          </div>
          <div className="metric-row">
            <div className="metric-item">
              <span className="label">parse_ok</span>
              <span className="value">
                {row.parse_ok ? <Badge variant="success">yes</Badge> : <Badge variant="danger">no</Badge>}
              </span>
            </div>
            <div className="metric-item">
              <span className="label">finish_reason</span>
              <span className="value">{row.finish_reason ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">latency</span>
              <span className="value">{milliseconds(row.latency_ms)}</span>
            </div>
            <div className="metric-item">
              <span className="label">tokens</span>
              <span className="value">{row.total_tokens ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">input</span>
              <span className="value">{row.input_tokens ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">output</span>
              <span className="value">{row.output_tokens ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">reasoning</span>
              <span className="value">{row.reasoning_tokens ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">cost</span>
              <span className="value">${row.estimated_cost_usd ?? "—"}</span>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Raw Model Output" />
          <pre className="raw-text" role="region" aria-label="raw_text">
            {row.raw_text}
          </pre>
        </Card>
      </div>

      {byArm && byArm.length > 0 ? (
        <Card style={{ marginBottom: "var(--space-6)" }}>
          <CardHeader title="Same Task Across Arms" />
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="no-sort">context_arm</th>
                  <th className="no-sort">score</th>
                  <th className="no-sort">tokens</th>
                  <th className="no-sort">latency</th>
                  <th className="no-sort">run_id</th>
                  <th className="no-sort">open</th>
                </tr>
              </thead>
              <tbody>
                {byArm.map((r) => (
                  <tr key={`${r.run_id}-${r.task_index}-${r.context_arm ?? ""}`}>
                    <td>{r.context_arm ?? <span className="muted">—</span>}</td>
                    <td className="mono" style={{ color: "var(--accent-warm)", fontWeight: 600 }}>
                      {decimal(primaryScore(r))}
                    </td>
                    <td className="mono">{r.total_tokens ?? <span className="muted">—</span>}</td>
                    <td className="mono">{r.latency_ms ?? <span className="muted">—</span>}</td>
                    <td className="mono">{r.run_id}</td>
                    <td>
                      <Link to={`/answers/${encodeURIComponent(r.run_id)}/${r.task_index}`}>open</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      <Card>
        <div className="tab-bar">
          <button className={activeTab === "parsed" ? "active" : ""} onClick={() => setActiveTab("parsed")}>
            parsed_json
          </button>
          <button className={activeTab === "score" ? "active" : ""} onClick={() => setActiveTab("score")}>
            score_json
          </button>
          <button className={activeTab === "usage" ? "active" : ""} onClick={() => setActiveTab("usage")}>
            usage_json
          </button>
        </div>
        {activeTab === "parsed" && <JsonBlock value={row.parsed_json} />}
        {activeTab === "score" && <JsonBlock value={row.score_json} />}
        {activeTab === "usage" && <JsonBlock value={row.usage_json} />}
      </Card>
    </div>
  );
}

function displayCell(value: unknown) {
  if (Array.isArray(value)) return value.length > 0 ? value.join(", ") : "—";
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

function SourceSection({
  title,
  rows,
  columns,
}: {
  title: string;
  rows: SourceChartSectionRow[];
  columns: string[];
}) {
  return (
    <section style={{ marginTop: "var(--space-5)" }}>
      <h3 style={{ margin: "0 0 var(--space-3)", fontSize: "0.95rem" }}>
        {title} <span className="muted">({rows.length})</span>
      </h3>
      {rows.length === 0 ? (
        <p className="muted">No source FHIR rows in this section.</p>
      ) : (
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                {columns.map((column) => (
                  <th key={column} className="no-sort">{column}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, 80).map((row, index) => (
                <tr key={`${title}-${index}`}>
                  {columns.map((column) => (
                    <td key={column}>{displayCell(row[column])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length > 80 ? <p className="muted">Showing first 80 of {rows.length} rows.</p> : null}
        </div>
      )}
    </section>
  );
}

function SourceChartPanel({ source }: { source: SourceChartBundle | null }) {
  if (!source) {
    return <p className="muted">Source chart request has not loaded yet.</p>;
  }
  if (source.source_status !== "matched" || !source.chart) {
    return (
      <JsonBlock
        value={{
          status: source.source_status,
          patient_id: source.patient_id,
          source_root: source.source_root,
          bundle_path: source.bundle_path,
        }}
      />
    );
  }
  const chart = source.chart;
  return (
    <div>
      <div className="metric-note-panel" style={{ marginBottom: "var(--space-5)" }}>
        <strong>Source chart:</strong> Original Synthea FHIR bundle from {source.bundle_path}. This is separate
        from the normalized experiment fixture shown in the `full_raw_chart` tab.
      </div>
      <div className="metric-row">
        {Object.entries(chart.demographics).map(([key, value]) => (
          <div className="metric-item" key={key}>
            <span className="label">{key}</span>
            <span className="value">{displayCell(value)}</span>
          </div>
        ))}
      </div>
      <SourceSection title="Encounters" rows={chart.encounters} columns={["date", "class", "status", "type", "reason", "id"]} />
      <SourceSection title="Conditions" rows={chart.conditions} columns={["date", "condition", "status", "encounter"]} />
      <SourceSection title="Medications" rows={chart.medications} columns={["date", "medication", "status", "encounter"]} />
      <SourceSection title="Observations" rows={chart.observations} columns={["date", "observation", "value", "status", "encounter"]} />
      <SourceSection title="Procedures" rows={chart.procedures} columns={["date", "procedure", "status", "encounter"]} />
      <JsonBlock value={{ bundle_meta: source.bundle_meta, counts: chart.counts }} title="FHIR bundle metadata" />
    </div>
  );
}
