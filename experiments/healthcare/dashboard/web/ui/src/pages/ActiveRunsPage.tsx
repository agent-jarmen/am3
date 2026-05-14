import { useEffect, useMemo, useState } from "react";
import { ApiError, apiGet, type ActiveLog, type ActiveRunsResponse } from "../api/client";
import { Badge } from "../components/Badge";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonTable } from "../components/Skeleton";

const POLL_MS = 8000;

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function progressLabel(log: ActiveLog): string {
  if (log.progress_current && log.progress_total) {
    return `${log.progress_current}/${log.progress_total}`;
  }
  return "not detected";
}

export default function ActiveRunsPage() {
  const [data, setData] = useState<ActiveRunsResponse | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function load() {
      try {
        const next = await apiGet<ActiveRunsResponse>("/active-runs");
        if (cancelled) return;
        setData(next);
        setError(null);
        setSelectedPath((current) => current ?? next.logs[0]?.path ?? null);
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      } finally {
        if (!cancelled) {
          timer = window.setTimeout(load, POLL_MS);
        }
      }
    }

    load();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, []);

  const selectedLog = useMemo(
    () => data?.logs.find((log) => log.path === selectedPath) ?? data?.logs[0] ?? null,
    [data, selectedPath],
  );

  if (error && !data) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Active Experiments" description="Live process and log view for Hetzner experiment runs." />
        <div className="error-panel" role="alert">
          Could not load active runs: {error}
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Active Experiments" description="Live process and log view for Hetzner experiment runs." />
        <Card>
          <CardHeader title="Checking Hetzner run state" />
          <SkeletonTable rows={5} cols={4} />
        </Card>
      </div>
    );
  }

  const hasActiveProcesses = data.active_processes.length > 0;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Active Experiments"
        description="Follow active experiment processes, arm-level logs, and latest task progress without leaving the dashboard."
      />

      <div className="active-run-summary">
        <Card glow={hasActiveProcesses}>
          <span className={`status-dot ${hasActiveProcesses ? "live" : "warn"}`} />
          <div>
            <span className="metric-label">Process State</span>
            <strong>{hasActiveProcesses ? `${data.active_processes.length} active` : "no active runners"}</strong>
          </div>
        </Card>
        <Card>
          <span className="status-dot live" />
          <div>
            <span className="metric-label">Auto Refresh</span>
            <strong>{POLL_MS / 1000}s</strong>
          </div>
        </Card>
        <Card>
          <span className="status-dot live" />
          <div>
            <span className="metric-label">Last Checked</span>
            <strong className="mono">{new Date(data.checked_at).toLocaleTimeString()}</strong>
          </div>
        </Card>
      </div>

      <div className="grid-2 active-run-layout">
        <Card>
          <CardHeader title="Active Processes" action={<Badge variant={hasActiveProcesses ? "success" : "warning"}>{hasActiveProcesses ? "running" : "idle"}</Badge>} />
          {data.active_processes.length === 0 ? (
            <p className="muted">No matching experiment process is currently running.</p>
          ) : (
            <div className="active-process-list">
              {data.active_processes.map((process) => (
                <div className="active-process-card" key={`${process.pid}-${process.command}`}>
                  <div className="active-process-topline">
                    <Badge variant="success">PID {process.pid}</Badge>
                    <span>{process.experiment}</span>
                    {process.context_arm ? <strong>{process.context_arm}</strong> : null}
                  </div>
                  <div className="mono active-command">{process.command}</div>
                  {process.log_path ? <div className="muted mono">log: {process.log_path}</div> : null}
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <CardHeader title="Recent Logs" action={<span className="muted mono">{data.log_dir}</span>} />
          <div className="active-log-list">
            {data.logs.map((log) => (
              <button
                type="button"
                key={log.path}
                className={`active-log-button ${selectedLog?.path === log.path ? "active" : ""}`}
                onClick={() => setSelectedPath(log.path)}
              >
                <span>{log.name}</span>
                <small>
                  {log.context_arm ?? "orchestrator"} · {progressLabel(log)} · {formatBytes(log.size_bytes)}
                </small>
              </button>
            ))}
          </div>
        </Card>
      </div>

      <Card className="active-tail-card">
        <CardHeader
          title={selectedLog ? `Tail: ${selectedLog.name}` : "Tail"}
          action={
            selectedLog ? (
              <span className="muted mono">
                modified {new Date(selectedLog.modified_at).toLocaleTimeString()}
              </span>
            ) : null
          }
        />
        {selectedLog ? (
          <pre className="log-tail">
            {selectedLog.tail.length > 0 ? selectedLog.tail.join("\n") : "No tail lines available."}
          </pre>
        ) : (
          <p className="muted">No experiment logs found.</p>
        )}
      </Card>
    </div>
  );
}
