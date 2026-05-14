import { AgenticMemoryWorkspaceShell } from "./shells/AgenticMemoryWorkspaceShell";
import { OpenClawShell } from "./shells/OpenClawShell";

export type NavView = "overview" | "agents" | "memory" | "search" | "workspace" | "settings";
export type DashboardShell = "openclaw" | "workspace";

export type DashboardRouteState = {
  shell: DashboardShell;
  view: NavView;
  workspaceMode: "default" | "canvas" | "draw";
  workspaceBoardId: string | null;
};

function isNavView(value: string | null): value is NavView {
  return (
    value === "overview" ||
    value === "agents" ||
    value === "memory" ||
    value === "search" ||
    value === "workspace" ||
    value === "settings"
  );
}

/**
 * Resolve the top-level dashboard shell from URL state.
 *
 * The React bundle intentionally serves two shells over shared workspace guts:
 *
 * - `app=openclaw`: local OpenClaw companion dashboard.
 * - `app=workspace`: first-party Agentic Memory workspace product shell.
 *
 * The `workspace.*` hostname remains a product-host shortcut that forces the
 * first-party workspace shell into full canvas mode for dedicated workspace
 * deployments.
 */
export function resolveInitialDashboardState(search: string, hostname: string): DashboardRouteState {
  const params = new URLSearchParams(search);
  const requestedView = params.get("view");
  const requestedShell = params.get("app");
  const isWorkspaceHost = hostname.toLowerCase().startsWith("workspace.");
  const shouldUseWorkspaceShell = isWorkspaceHost || requestedShell === "workspace";

  return {
    shell: shouldUseWorkspaceShell ? "workspace" : "openclaw",
    view: shouldUseWorkspaceShell ? "workspace" : isNavView(requestedView) ? requestedView : "overview",
    workspaceMode: params.get("draw") === "1" ? "draw" : isWorkspaceHost || params.get("canvas") === "1" ? "canvas" : "default",
    workspaceBoardId: params.get("board"),
  };
}

function readInitialDashboardState(): DashboardRouteState {
  if (typeof window === "undefined") {
    return {
      shell: "openclaw",
      view: "overview",
      workspaceMode: "default",
      workspaceBoardId: null,
    };
  }

  return resolveInitialDashboardState(window.location.search, window.location.hostname);
}

export default function App() {
  const routeState = readInitialDashboardState();

  if (routeState.shell === "workspace") {
    return <AgenticMemoryWorkspaceShell routeState={routeState} />;
  }

  return <OpenClawShell routeState={routeState} />;
}
