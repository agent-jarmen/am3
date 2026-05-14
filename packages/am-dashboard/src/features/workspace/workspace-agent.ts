/**
 * Agent binding metadata for shared workspace surfaces.
 *
 * Notes, canvas, graph search, and graph visualization are the shared "guts"
 * of the product. The surrounding shell decides which agent is attached to
 * those guts:
 *
 * - OpenClaw shell: the assistant represents the user's local OpenClaw agent.
 * - Agentic Memory shell: the assistant represents our first-party workspace agent.
 *
 * Keeping this as explicit data prevents the workspace components from growing
 * OpenClaw-specific assumptions while still letting each shell explain which
 * runtime is answering chat and note-edit requests.
 */
export type WorkspaceAgentMode = "agentic-memory" | "openclaw";

export type WorkspaceAgentBinding = {
  mode: WorkspaceAgentMode;
  displayName: string;
  chatSourceLabel: string;
  noteEditSourceLabel: string;
  welcomeMessage: string;
};

export const AGENTIC_MEMORY_AGENT_BINDING: WorkspaceAgentBinding = {
  mode: "agentic-memory",
  displayName: "Agentic Memory agent",
  chatSourceLabel: "Agentic Memory workspace agent",
  noteEditSourceLabel: "Agentic Memory note agent",
  welcomeMessage:
    "I can inspect the current workspace canvas, summarize the board, and help connect notes, entities, and graph context.",
};

export const OPENCLAW_AGENT_BINDING: WorkspaceAgentBinding = {
  mode: "openclaw",
  displayName: "OpenClaw agent",
  chatSourceLabel: "OpenClaw-connected workspace agent",
  noteEditSourceLabel: "OpenClaw note agent",
  welcomeMessage:
    "I can inspect this OpenClaw-connected canvas snapshot, summarize what the local agent can see, and suggest what to place or connect next.",
};
