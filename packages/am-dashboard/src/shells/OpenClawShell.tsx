import { startTransition, useEffect, useState } from "react";
import type {
  AgentSession,
  BootstrapPayload,
  DashboardSummaryPayload,
  HealthDetailedPayload,
  ProductStatusPayload,
  RecentSearchPayload,
  WorkspacesPayload,
  Workspace,
} from "../dashboard-types";
import { WorkspacePane } from "../features/workspace/WorkspacePane";
import { OPENCLAW_AGENT_BINDING } from "../features/workspace/workspace-agent";
import {
  fetchAgentSessions,
  fetchBootstrap,
  fetchDashboardSummary,
  fetchHealthDetailed,
  fetchProductStatus,
  fetchRecentSearches,
  fetchWorkspaces,
} from "../lib/api";
import { fetchWorkspaceProjects, fetchWorkspaceRepos } from "../features/workspace/workspace-api";
import type { DashboardRouteState, NavView } from "../App";

type DashboardData = {
  bootstrap: BootstrapPayload;
  productStatus: ProductStatusPayload;
  summary: DashboardSummaryPayload;
  health: HealthDetailedPayload;
  recentSearches: RecentSearchPayload;
  workspaces: WorkspacesPayload;
};

type OpenClawShellProps = {
  routeState: DashboardRouteState;
};

const NAV_ITEMS: Array<{ id: NavView; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "agents", label: "Agents" },
  { id: "memory", label: "Memory" },
  { id: "search", label: "Search" },
  { id: "workspace", label: "Workspace" },
  { id: "settings", label: "Settings" },
];

async function loadDashboardData(): Promise<DashboardData> {
  const [bootstrap, productStatus, summary, health, recentSearches, workspaces] = await Promise.all([
    fetchBootstrap(),
    fetchProductStatus(),
    fetchDashboardSummary(),
    fetchHealthDetailed(),
    fetchRecentSearches(),
    fetchWorkspaces(),
  ]);
  return { bootstrap, productStatus, summary, health, recentSearches, workspaces };
}

function navigateScope(scope: { repo_id?: string; project_id?: string }) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  url.searchParams.set("view", "workspace");
  if (scope.repo_id) {
    url.searchParams.set("repo_id", scope.repo_id);
    url.searchParams.delete("project_id");
  } else if (scope.project_id) {
    url.searchParams.set("project_id", scope.project_id);
    url.searchParams.delete("repo_id");
  } else {
    url.searchParams.delete("repo_id");
    url.searchParams.delete("project_id");
  }
  window.location.href = url.toString();
}

function ScopeRow({
  name,
  count,
  isActive,
  onClick,
}: {
  name: string;
  count: number;
  isActive: boolean;
  onClick: () => void;
}) {
  return (
    <div
      className={`list-item ${isActive ? "is-active" : ""}`}
      onClick={onClick}
      role="button"
      tabIndex={0}
      style={{
        padding: "4px 0",
        fontSize: 12,
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        gap: 8,
      }}
      title={name}
    >
      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{name}</span>
      <span style={{ fontSize: 10, color: "var(--ink-muted)", fontFamily: "var(--font-mono)", flexShrink: 0 }}>
        {count}
      </span>
    </div>
  );
}

function flattenAgents(workspaces: Workspace[]) {
  return workspaces.flatMap((workspace) =>
    workspace.devices.flatMap((device) =>
      device.agents.map((agent) => ({
        workspaceId: workspace.workspace_id,
        deviceId: device.device_id,
        agentId: agent.agent_id,
        status: agent.status,
        projectId: agent.project_id,
      })),
    ),
  );
}

export function OpenClawShell({ routeState }: OpenClawShellProps) {
  const [view, setView] = useState<NavView>(routeState.view);
  const [data, setData] = useState<DashboardData | null>(null);
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<string | null>(null);
  const [selectedAgentSessions, setSelectedAgentSessions] = useState<AgentSession[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [repos, setRepos] = useState<Array<{ repo_id: string; count: number }>>([]);
  const [projects, setProjects] = useState<Array<{ project_id: string; count: number }>>([]);
  const [scopesOpen, setScopesOpen] = useState(true);
  const isCanvasFocusedWorkspace = view === "workspace" && routeState.workspaceMode === "canvas";

  useEffect(() => {
    let cancelled = false;
    if (isCanvasFocusedWorkspace) {
      setIsLoading(false);
      return () => { cancelled = true; };
    }
    async function hydrate() {
      try {
        const next = await loadDashboardData();
        if (cancelled) return;
        startTransition(() => {
          setData(next);
          const firstAgent = flattenAgents(next.workspaces.workspaces)[0];
          setSelectedAgentId((current) => current ?? firstAgent?.agentId ?? null);
          setSelectedWorkspaceId((current) => current ?? firstAgent?.workspaceId ?? null);
          setError(null);
        });
      } catch (loadError) {
        if (!cancelled) setError(loadError instanceof Error ? loadError.message : String(loadError));
      } finally {
        if (!cancelled) { setIsLoading(false); setIsRefreshing(false); }
      }
    }
    hydrate();

    // Load repos and projects for the sidebar scopes section
    async function loadScopes() {
      try {
        const [repoList, projectList] = await Promise.all([
          fetchWorkspaceRepos(),
          fetchWorkspaceProjects(),
        ]);
        if (!cancelled) {
          setRepos(repoList);
          setProjects(projectList);
        }
      } catch {
        // Non-critical: scopes section stays empty if Ladybug is unavailable
      }
    }
    loadScopes();
    const interval = window.setInterval(() => { setIsRefreshing(true); hydrate(); }, 30000);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [isCanvasFocusedWorkspace]);

  useEffect(() => {
    let cancelled = false;
    if (!selectedAgentId) { setSelectedAgentSessions([]); return; }
    const agentId = selectedAgentId;
    async function hydrateAgentSessions() {
      try {
        const response = await fetchAgentSessions(agentId, selectedWorkspaceId);
        if (!cancelled) setSelectedAgentSessions(response.sessions);
      } catch { if (!cancelled) setSelectedAgentSessions([]); }
    }
    hydrateAgentSessions();
    return () => { cancelled = true; };
  }, [selectedAgentId, selectedWorkspaceId]);

  async function handleRefresh() {
    setIsRefreshing(true);
    try {
      const next = await loadDashboardData();
      startTransition(() => { setData(next); setError(null); });
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : String(refreshError));
    } finally {
      setIsRefreshing(false);
    }
  }

  if (isCanvasFocusedWorkspace) {
    return (
      <div className="app-shell">
        <header className="top-bar">
          <div className="top-bar-brand">Agentic Memory</div>
        </header>
        <div className="workspace-layout">
          <main className="main-content" style={{ padding: 0 }}>
            <WorkspacePane
              mode={routeState.workspaceMode}
              initialBoardId={routeState.workspaceBoardId}
              agentBinding={OPENCLAW_AGENT_BINDING}
              showFloatingChat
            />
          </main>
        </div>
      </div>
    );
  }

  if (isLoading) {
    return <div className="screen-state">Loading OpenClaw control plane...</div>;
  }

  if (!data) {
    return <div className="screen-state error-state">Dashboard failed: {error ?? "unknown error"}</div>;
  }

  const agents = flattenAgents(data.workspaces.workspaces);
  const summary = data.summary.summary;

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="top-bar">
        <div className="top-bar-brand">Agentic Memory</div>
        <nav className="top-bar-nav">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              className={view === item.id ? "is-active" : ""}
              onClick={() => setView(item.id)}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="top-bar-agent">
          <span className="agent-dot" />
          <span>Agent</span>
        </div>
      </header>

      <div className="workspace-layout">
        {/* Sidebar */}
        <aside className="sidebar" style={{ width: 220 }}>
          <div className="sidebar-section">
            <div className="sidebar-section-header">
              <span className="label">Control Plane</span>
            </div>
            <p style={{ color: "var(--ink-secondary)", fontSize: 13, padding: "0 12px", margin: "0 0 12px" }}>
              Operator-grade visibility for OpenClaw memory capture, search quality, and workspace state.
            </p>
          </div>

          <div className="sidebar-section">
            <div className="sidebar-section-header">
              <span className="label">Backend</span>
            </div>
            <div style={{ display: "grid", gap: 8, padding: "0 12px" }}>
              <div style={{ display: "grid", gap: 2 }}>
                <span className="label" style={{ fontSize: 10 }}>URL</span>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--ink-secondary)" }}>{data.bootstrap.backend.url}</span>
              </div>
              <div style={{ display: "grid", gap: 2 }}>
                <span className="label" style={{ fontSize: 10 }}>Auth</span>
                <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{data.bootstrap.backend.auth_configured ? "Configured" : "Missing"}</span>
              </div>
            </div>
          </div>

          <div className="sidebar-section">
            <div className="sidebar-section-header">
              <span className="label">Views</span>
            </div>
            {NAV_ITEMS.map((item) => (
              <div
                key={item.id}
                className={`list-item ${view === item.id ? "is-active" : ""}`}
                onClick={() => setView(item.id)}
                role="button"
                tabIndex={0}
              >
                {item.label}
              </div>
            ))}
          </div>

          <div className="sidebar-section">
            <div
              className="sidebar-section-header"
              style={{ cursor: "pointer" }}
              onClick={() => setScopesOpen((s) => !s)}
              role="button"
              tabIndex={0}
            >
              <span className="label">Scopes</span>
              <span style={{ fontSize: 11, color: "var(--ink-muted)" }}>{scopesOpen ? "−" : "+"}</span>
            </div>
            {scopesOpen && (
              <>
                {repos.length > 0 && (
                  <div style={{ padding: "0 12px", marginBottom: 8 }}>
                    <span className="label" style={{ fontSize: 10, display: "block", marginBottom: 4 }}>Repos</span>
                    {repos.map((repo) => (
                      <ScopeRow
                        key={repo.repo_id}
                        name={repo.repo_id.replace(/\\/g, "/").split("/").pop() ?? repo.repo_id}
                        count={repo.count}
                        isActive={new URLSearchParams(typeof window !== "undefined" ? window.location.search : "").get("repo_id") === repo.repo_id}
                        onClick={() => navigateScope({ repo_id: repo.repo_id })}
                      />
                    ))}
                  </div>
                )}
                {projects.length > 0 && (
                  <div style={{ padding: "0 12px" }}>
                    <span className="label" style={{ fontSize: 10, display: "block", marginBottom: 4 }}>Projects</span>
                    {projects.map((project) => (
                      <ScopeRow
                        key={project.project_id}
                        name={project.project_id}
                        count={project.count}
                        isActive={new URLSearchParams(typeof window !== "undefined" ? window.location.search : "").get("project_id") === project.project_id}
                        onClick={() => navigateScope({ project_id: project.project_id })}
                      />
                    ))}
                  </div>
                )}
                {(repos.length > 0 || projects.length > 0) && (
                  <div style={{ padding: "4px 12px" }}>
                    <button
                      type="button"
                      className="scope-clear-btn"
                      onClick={() => navigateScope({})}
                      style={{
                        fontSize: 11,
                        color: "var(--ink-muted)",
                        background: "transparent",
                        border: "none",
                        cursor: "pointer",
                        padding: "2px 0",
                      }}
                    >
                      Clear scope
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        </aside>

        {/* Main Content */}
        <main className="main-content" style={{ padding: "16px 20px", gap: 16, display: "flex", flexDirection: "column" }}>
          {error ? <div className="error-banner">{error}</div> : null}

          {/* Compact Header */}
          {view === "workspace" ? null : (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
              <div>
                <div className="label" style={{ marginBottom: 4 }}>OpenClaw Fleet</div>
                <h2 style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>Dashboard</h2>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div className="panel" style={{ padding: "10px 16px", display: "flex", alignItems: "center", gap: 8 }}>
                  <span className="label">Health Score</span>
                  <span style={{ fontSize: 20, fontWeight: 600, fontFamily: "var(--font-mono)" }}>{summary.health_score}</span>
                </div>
                <button className="btn btn-secondary" onClick={handleRefresh}>
                  {isRefreshing ? "Refreshing..." : "Refresh"}
                </button>
              </div>
            </div>
          )}

          {view === "overview" ? (
            <>
              {/* Metrics */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
                {summary.cards.map((card) => (
                  <div key={card.key} className="panel" style={{ padding: 16 }}>
                    <div className="label" style={{ marginBottom: 8 }}>{card.label}</div>
                    <div style={{ fontSize: 28, fontWeight: 600, marginBottom: 4 }}>
                      {card.value}{card.unit ?? ""}
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{card.description}</div>
                  </div>
                ))}
              </div>

              {/* Two columns */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
                <div className="panel">
                  <div className="panel-header">
                    <h4>Runtime Summary</h4>
                  </div>
                  <div className="panel-body" style={{ display: "grid", gap: 8 }}>
                    <div className="list-item static">Repos tracked: {data.productStatus.summary.repo_count}</div>
                    <div className="list-item static">Integrations: {data.productStatus.summary.integration_count ?? 0}</div>
                    <div className="list-item static">Active projects: {data.productStatus.summary.active_project_count ?? 0}</div>
                    <div className="list-item static">Event log size: {data.productStatus.summary.event_count ?? 0}</div>
                  </div>
                </div>

                <div className="panel">
                  <div className="panel-header">
                    <h4>Recent Search Activity</h4>
                  </div>
                  <div className="panel-body" style={{ display: "grid", gap: 8 }}>
                    {data.recentSearches.recent_searches.length === 0 ? (
                      <div style={{ color: "var(--ink-muted)", fontSize: 13 }}>No search activity recorded yet.</div>
                    ) : (
                      data.recentSearches.recent_searches.map((item) => (
                        <div key={`${item.event_type}:${item.timestamp}:${item.session_id}`} className="list-item static">
                          <strong style={{ fontSize: 13 }}>{item.query ?? "Search query missing"}</strong>
                          <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                            {item.event_type} - {item.workspace_id ?? "unknown workspace"} - {item.result_count ?? 0} hits
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </>
          ) : null}

          {view === "agents" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              <div className="panel">
                <div className="panel-header"><h4>OpenClaw Fleet</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 4 }}>
                  {agents.map((agent) => (
                    <button
                      key={`${agent.workspaceId}:${agent.deviceId}:${agent.agentId}`}
                      type="button"
                      className={`list-item ${selectedAgentId === agent.agentId ? "is-active" : ""}`}
                      onClick={() => { setSelectedAgentId(agent.agentId); setSelectedWorkspaceId(agent.workspaceId); }}
                    >
                      <strong style={{ fontSize: 13 }}>{agent.agentId}</strong>
                      <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                        {agent.workspaceId} - {agent.deviceId} - {agent.status}
                      </span>
                      <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>{agent.projectId ?? "no active project"}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="panel">
                <div className="panel-header"><h4>Agent Detail</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 8 }}>
                  {selectedAgentSessions.length === 0 ? (
                    <div style={{ color: "var(--ink-muted)", fontSize: 13 }}>Select an agent to inspect its registered sessions.</div>
                  ) : (
                    selectedAgentSessions.map((session) => (
                      <div key={session.session_id} className="list-item static">
                        <strong style={{ fontSize: 13 }}>{session.session_id}</strong>
                        <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                          {session.workspace_id} - {session.device_id ?? "unknown device"} - {session.mode ?? "mode unknown"}
                        </span>
                        <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                          project {session.project_id ?? "none"} - {session.event_count} events
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          ) : null}

          {view === "memory" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              <div className="panel">
                <div className="panel-header"><h4>Runtime Components</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 4 }}>
                  {data.health.components.map((component) => (
                    <div key={component.component} className="list-item static">
                      <strong style={{ fontSize: 13 }}>{component.component}</strong>
                      <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{component.status}</span>
                      <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>{component.updated_at ?? "No timestamp"}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="panel">
                <div className="panel-header"><h4>Request Metrics</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 4 }}>
                  {data.health.request_metrics.map((metric) => (
                    <div key={`${metric.method}:${metric.path}:${metric.status_code}`} className="list-item static">
                      <strong style={{ fontSize: 13 }}>{metric.path}</strong>
                      <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                        {metric.method} - {metric.status_code} - {metric.count} requests - avg {(metric.avg_seconds ?? 0).toFixed(2)}s
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}

          {view === "search" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              <div className="panel">
                <div className="panel-header"><h4>Recent Searches</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 4 }}>
                  {data.recentSearches.recent_searches.map((item) => (
                    <div key={`${item.timestamp}:${item.query}`} className="list-item static">
                      <strong style={{ fontSize: 13 }}>{item.query ?? "Unknown query"}</strong>
                      <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                        {item.agent_id ?? "unknown agent"} - {item.result_count ?? 0} hits - {item.event_type}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="panel">
                <div className="panel-header"><h4>Error Budget</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 4 }}>
                  {data.health.error_metrics.length === 0 ? (
                    <div style={{ color: "var(--ink-muted)", fontSize: 13 }}>No normalized API errors recorded.</div>
                  ) : (
                    data.health.error_metrics.map((metric) => (
                      <div key={`${metric.code}:${metric.path}:${metric.status_code}`} className="list-item static">
                        <strong style={{ fontSize: 13 }}>{metric.code}</strong>
                        <span style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                          {metric.path} - {metric.status_code} - {metric.count} responses
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          ) : null}

          {view === "workspace" ? (
            <WorkspacePane
              mode={routeState.workspaceMode}
              initialBoardId={routeState.workspaceBoardId}
              agentBinding={OPENCLAW_AGENT_BINDING}
              showFloatingChat
            />
          ) : null}

          {view === "settings" ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              <div className="panel">
                <div className="panel-header"><h4>Shell Configuration</h4></div>
                <div className="panel-body" style={{ display: "grid", gap: 8 }}>
                  <div className="list-item static">Desktop shell command: {data.bootstrap.shell.dev_command}</div>
                  <div className="list-item static">Shell version: {data.bootstrap.shell.version}</div>
                  <div className="list-item static">Backend URL: {data.bootstrap.backend.url}</div>
                  <div className="list-item static">Auth configured: {data.bootstrap.backend.auth_configured ? "yes" : "no"}</div>
                </div>
              </div>

              <div className="panel">
                <div className="panel-header"><h4>Companion Role</h4></div>
                <div className="panel-body">
                  <p style={{ color: "var(--ink-secondary)", fontSize: 13, lineHeight: 1.6 }}>
                    This shell is the OpenClaw-local companion. It ships the same workspace guts as the first-party product shell, but binds the assistant surface to the user's OpenClaw runtime.
                  </p>
                </div>
              </div>
            </div>
          ) : null}
        </main>
      </div>
    </div>
  );
}
