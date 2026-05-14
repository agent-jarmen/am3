import { useState } from "react";
import type { DashboardRouteState } from "../App";
import { WorkspacePane } from "../features/workspace/WorkspacePane";
import { AGENTIC_MEMORY_AGENT_BINDING } from "../features/workspace/workspace-agent";

const SIDEBAR_NAV = [
  { id: "graph" as const, label: "Explore" },
  { id: "boards" as const, label: "Canvases" },
  { id: "canvas" as const, label: "Canvas" },
  { id: "draw" as const, label: "Draw" },
  { id: "settings" as const, label: "Settings" },
];

type NavId = (typeof SIDEBAR_NAV)[number]["id"] | "draw";

export function AgenticMemoryWorkspaceShell({ routeState }: { routeState: DashboardRouteState }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [agentOpen, setAgentOpen] = useState(true);
  const [cypherOpen, setCypherOpen] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<Array<{ role: "user" | "assistant"; content: string }>>([
    { role: "assistant", content: "I'm your Agentic Memory assistant. Ask me about your graph, notes, or canvas." },
  ]);

  function handleSendMessage() {
    if (!chatInput.trim()) return;
    setChatMessages((prev) => [...prev, { role: "user", content: chatInput.trim() }]);
    setChatInput("");
    setTimeout(() => {
      setChatMessages((prev) => [
        ...prev,
        { role: "assistant", content: "I can see your graph has nodes ready for inspection. What would you like to explore?" },
      ]);
    }, 600);
  }

  function navigateShell(view: NavId) {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    url.searchParams.set("app", "workspace");
    url.searchParams.delete("canvas");
    url.searchParams.delete("draw");
    if (view === "canvas") {
      url.searchParams.set("canvas", "1");
    } else if (view === "draw") {
      url.searchParams.set("draw", "1");
    }
    window.location.href = url.toString();
  }

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="top-bar">
        <button className="btn-icon" onClick={() => setSidebarOpen((s) => !s)} aria-label="Toggle sidebar">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M2 4h12M2 8h12M2 12h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </button>
        <div className="top-bar-brand">Agentic Memory</div>
        <div className="top-bar-spacer" />
        <div className="top-bar-agent">
          <span className="agent-dot" />
          <span>Agent</span>
        </div>
        <button className="btn-icon" onClick={() => setAgentOpen((s) => !s)} aria-label="Toggle agent panel">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M8 2a6 6 0 0 1 6 6c0 3.314-2.686 6-6 6S2 11.314 2 8s2.686-6 6-6z" stroke="currentColor" strokeWidth="1.5" />
            <circle cx="8" cy="8" r="2" fill="currentColor" />
          </svg>
        </button>
      </header>

      {/* Main Layout */}
      <div className={`workspace-layout ${routeState.workspaceMode === "canvas" || routeState.workspaceMode === "draw" ? "is-canvas-fullscreen" : ""}`}>
        {/* Sidebar */}
        <aside className={sidebarOpen ? "sidebar" : "sidebar is-collapsed"}>
          <div className="sidebar-section">
            <div className="sidebar-section-header">
              <span className="label">Navigate</span>
            </div>
            {SIDEBAR_NAV.map((item) => (
              <div key={item.id}>
                <div
                  className={`list-item ${(routeState.workspaceMode === "canvas" || routeState.workspaceMode === "draw") && item.id === "canvas" ? "is-active" : ""}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => navigateShell(item.id)}
                  onKeyDown={(e) => { if (e.key === "Enter") navigateShell(item.id); }}
                >
                  {item.label}
                </div>
                {item.children?.map((child) => (
                  <div
                    key={child.id}
                    className={`list-item list-item-sub ${routeState.workspaceMode === "draw" && child.id === "draw" ? "is-active" : ""}`}
                    role="button"
                    tabIndex={0}
                    style={{ paddingLeft: "28px", fontSize: 12 }}
                    onClick={() => navigateShell(child.id)}
                    onKeyDown={(e) => { if (e.key === "Enter") navigateShell(child.id); }}
                  >
                    {child.label}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </aside>

        {/* Main Content */}
        <main className="main-content">
          <WorkspacePane
            mode={routeState.workspaceMode}
            initialBoardId={routeState.workspaceBoardId}
            agentBinding={AGENTIC_MEMORY_AGENT_BINDING}
          />
        </main>

        {/* Floating toggles for canvas fullscreen mode */}
        {(routeState.workspaceMode === "canvas" || routeState.workspaceMode === "draw") && (
          <button
            className="canvas-floating-toggle canvas-floating-toggle-sidebar"
            onClick={() => setSidebarOpen((s) => !s)}
            aria-label="Toggle sidebar"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M2 4h12M2 8h12M2 12h12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
          </button>
        )}

        {/* Agent Panel */}
        <aside className={agentOpen ? "agent-panel" : "agent-panel is-collapsed"}>
          <div className="agent-panel-header">
            <h4>Agent</h4>
            <button className="btn-icon" onClick={() => setAgentOpen(false)} aria-label="Close agent panel">
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M1 1l12 12M13 1L1 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <div className="agent-chat">
            {chatMessages.map((msg, i) => (
              <div key={i} className={`chat-message ${msg.role}`}>
                {msg.content}
              </div>
            ))}
          </div>
          <div className="chat-input-bar">
            <input
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSendMessage()}
              placeholder="Ask the agent..."
            />
            <button className="btn btn-primary" onClick={handleSendMessage} aria-label="Send">
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M1 7h12M7 1l6 6-6 6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        </aside>

        {/* Agent toggle - placed after panel so CSS sibling selector works */}
        {(routeState.workspaceMode === "canvas" || routeState.workspaceMode === "draw") && (
          <button
            className="canvas-floating-toggle canvas-floating-toggle-agent"
            onClick={() => setAgentOpen((s) => !s)}
            aria-label="Toggle agent panel"
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M8 2a6 6 0 0 1 6 6c0 3.314-2.686 6-6 6S2 11.314 2 8s2.686-6 6-6z" stroke="currentColor" strokeWidth="1.5" />
              <circle cx="8" cy="8" r="2" fill="currentColor" />
            </svg>
          </button>
        )}
      </div>

      {/* Cypher Shell */}
      <div className={cypherOpen ? "cypher-shell is-expanded" : "cypher-shell is-collapsed"}>
        <div className="cypher-shell-bar" onClick={() => setCypherOpen((s) => !s)}>
          <span className="label" style={{ fontFamily: "var(--font-mono)", textTransform: "none", letterSpacing: 0 }}>
            {cypherOpen ? "v" : ">"} CYPHER
          </span>
          <span style={{ color: "var(--ink-muted)", fontSize: 11 }}>
            Query your memory graph
          </span>
        </div>
        {cypherOpen && (
          <div className="cypher-shell-body">
            <textarea
              className="cypher-input"
              defaultValue="MATCH (n:Memory) WHERE n.repo_id = 'default' RETURN n LIMIT 10"
              spellCheck={false}
            />
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button className="btn btn-secondary">Clear</button>
              <button className="btn btn-primary">Run Query</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
