import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, apiGet, type AnswersPageResponse } from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonTable } from "../components/Skeleton";
import { primaryScore } from "../lib/metrics";

type SortKey = "exp3_focus_score" | "exp4_diagnostic_score" | "total_tokens" | "latency_ms" | "estimated_cost_usd";

export default function AnswersPage() {
  const [search, setSearch] = useSearchParams();
  const runId = search.get("run_id") ?? "";
  const experiment = search.get("experiment") ?? "";
  const contextArm = search.get("context_arm") ?? "";
  const patientId = search.get("patient_id") ?? "";
  const parseOkParam = search.get("parse_ok");
  const parseOk =
    parseOkParam === "true" ? true : parseOkParam === "false" ? false : null;
  const includeSmoke = search.get("include_smoke") === "true";

  const page = Math.max(1, Number(search.get("page") ?? "1") || 1);
  const sort = (search.get("sort") as SortKey | null) ?? "exp3_focus_score";
  const order = search.get("order") === "asc" ? "asc" : "desc";

  const [data, setData] = useState<AnswersPageResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const queryString = useMemo(() => {
    const p = new URLSearchParams();
    p.set("page", String(page));
    p.set("page_size", "50");
    p.set("sort", sort);
    p.set("order", order);
    if (runId) p.set("run_id", runId);
    if (experiment) p.set("experiment", experiment);
    if (contextArm) p.set("context_arm", contextArm);
    if (patientId) p.set("patient_id", patientId);
    if (parseOk !== null) p.set("parse_ok", parseOk ? "true" : "false");
    if (includeSmoke) p.set("include_smoke", "true");
    return `?${p.toString()}`;
  }, [page, sort, order, runId, experiment, contextArm, patientId, parseOk, includeSmoke]);

  const load = useCallback(async () => {
    try {
      const res = await apiGet<AnswersPageResponse>(`/answers${queryString}`);
      setData(res);
      setError(null);
    } catch (e) {
      setData(null);
      setError(e instanceof ApiError ? e.body ?? e.message : String(e));
    }
  }, [queryString]);

  useEffect(() => {
    void load();
  }, [load]);

  const setParam = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(search);
    for (const [k, v] of Object.entries(updates)) {
      if (v === null || v === "") {
        next.delete(k);
      } else {
        next.set(k, v);
      }
    }
    setSearch(next, { replace: true });
  };

  const onSort = (col: SortKey) => {
    if (sort === col) {
      setParam({ order: order === "asc" ? "desc" : "asc", page: "1" });
    } else {
      setParam({ sort: col, order: "desc", page: "1" });
    }
  };

  const sortIndicator = (col: SortKey) =>
    sort === col ? (order === "asc" ? " ▲" : " ▼") : "";

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Answers" description="Individual model answers with filtering and sorting." />
        <div className="error-panel" role="alert">Could not load answers: {error}</div>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Answers" description="Individual model answers with filtering and sorting." />
        <Card>
          <CardHeader title="Model Answers" />
          <div className="filter-bar">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} style={{ display: "flex", flexDirection: "column", gap: "var(--space-1)", minWidth: "12rem" }}>
                <div className="skeleton" style={{ width: "40%", height: "0.7rem" }} />
                <div className="skeleton" style={{ width: "100%", height: "2rem", borderRadius: "var(--radius-md)" }} />
              </div>
            ))}
          </div>
          <SkeletonTable rows={5} cols={11} />
        </Card>
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(data.total / data.page_size));

  return (
    <div className="animate-fade-in">
      <PageHeader title="Answers" description="Browse, filter, and sort individual model answers across all runs." />

      <Card>
        <CardHeader title="Model Answers" />

        <div className="filter-bar">
          <label>
            run_id
            <input
              value={runId}
              onChange={(ev) => setParam({ run_id: ev.target.value, page: "1" })}
              placeholder="filter"
            />
          </label>
          <label>
            experiment
            <input
              value={experiment}
              onChange={(ev) => setParam({ experiment: ev.target.value, page: "1" })}
              placeholder="filter"
            />
          </label>
          <label>
            context_arm
            <input
              value={contextArm}
              onChange={(ev) => setParam({ context_arm: ev.target.value, page: "1" })}
              placeholder="filter"
            />
          </label>
          <label>
            patient_id
            <input
              value={patientId}
              onChange={(ev) => setParam({ patient_id: ev.target.value, page: "1" })}
              placeholder="filter"
            />
          </label>
          <label>
            parse_ok
            <select
              value={parseOk === null ? "" : parseOk ? "true" : "false"}
              onChange={(ev) => {
                const v = ev.target.value;
                setParam({ parse_ok: v === "" ? null : v, page: "1" });
              }}
            >
              <option value="">any</option>
              <option value="true">true</option>
              <option value="false">false</option>
            </select>
          </label>
          <label style={{ flexDirection: "row", alignItems: "center", gap: "0.35rem" }}>
            <input
              type="checkbox"
              checked={includeSmoke}
              onChange={(ev) => setParam({ include_smoke: ev.target.checked ? "true" : null, page: "1" })}
            />
            include smoke rows
          </label>
        </div>

        <p className="muted" style={{ marginBottom: "var(--space-4)" }}>
          {data.total} row(s) · page {data.page} of {totalPages}
        </p>

        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th className="no-sort">detail</th>
                <th onClick={() => onSort("exp3_focus_score")}>
                  focus<span className="sort-icon">{sortIndicator("exp3_focus_score")}</span>
                </th>
                <th onClick={() => onSort("exp4_diagnostic_score")}>
                  diagnostic<span className="sort-icon">{sortIndicator("exp4_diagnostic_score")}</span>
                </th>
                <th onClick={() => onSort("total_tokens")}>
                  tokens<span className="sort-icon">{sortIndicator("total_tokens")}</span>
                </th>
                <th onClick={() => onSort("latency_ms")}>
                  latency_ms<span className="sort-icon">{sortIndicator("latency_ms")}</span>
                </th>
                <th onClick={() => onSort("estimated_cost_usd")}>
                  cost_usd<span className="sort-icon">{sortIndicator("estimated_cost_usd")}</span>
                </th>
                <th className="no-sort">task_id</th>
                <th className="no-sort">patient</th>
                <th className="no-sort">arm</th>
                <th className="no-sort">parse</th>
                <th className="no-sort">finish</th>
                <th className="no-sort">model</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((r) => (
                <tr key={`${r.run_id}-${r.task_index}`}>
                  <td>
                    <Link to={`/answers/${encodeURIComponent(r.run_id)}/${r.task_index}`}>open</Link>
                  </td>
                  <td className="mono" style={{ color: "var(--accent-warm)", fontWeight: 600 }}>
                    {primaryScore(r) ?? <span className="muted">—</span>}
                  </td>
                  <td className="mono">{r.exp4_diagnostic_score ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.total_tokens ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.latency_ms ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.estimated_cost_usd ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.task_id}</td>
                  <td>{r.patient_id ?? <span className="muted">—</span>}</td>
                  <td>{r.context_arm ?? <span className="muted">—</span>}</td>
                  <td>{r.parse_ok ? <Badge variant="success">yes</Badge> : <Badge variant="danger">no</Badge>}</td>
                  <td>{r.finish_reason ?? <span className="muted">—</span>}</td>
                  <td className="mono">{r.resolved_model ?? <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="pagination">
          <button type="button" disabled={page <= 1} onClick={() => setParam({ page: String(page - 1) })}>
            Previous
          </button>
          <span className="page-info">
            Page {page} / {totalPages}
          </span>
          <button type="button" disabled={page >= totalPages} onClick={() => setParam({ page: String(page + 1) })}>
            Next
          </button>
        </div>
      </Card>
    </div>
  );
}
