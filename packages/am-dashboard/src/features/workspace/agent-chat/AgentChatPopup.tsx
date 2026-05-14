import { useState, useCallback, useRef, useEffect } from "react";
import type { WorkspaceAgentBinding } from "../workspace-agent";
import { sendWorkspaceCanvasChat } from "../workspace-api";

export type AgentChatMessage = {
  role: "user" | "assistant";
  content: string;
};

type AgentChatPopupProps = {
  agentBinding: WorkspaceAgentBinding;
  workspaceId: string;
  boardId?: string | null;
  canvasContext?: string;
};

export function AgentChatPopup({
  agentBinding,
  workspaceId,
  boardId,
  canvasContext = "",
}: AgentChatPopupProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<AgentChatMessage[]>([
    { role: "assistant", content: agentBinding.welcomeMessage },
  ]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, isLoading]);

  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!text || isLoading) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setIsLoading(true);

    try {
      const response = await sendWorkspaceCanvasChat({
        workspace_id: workspaceId,
        board_id: boardId ?? null,
        prompt: text,
        canvas_context: canvasContext,
        agent_mode: agentBinding.mode,
      });

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.answer,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Error: ${err instanceof Error ? err.message : String(err)}`,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  }, [input, isLoading, workspaceId, boardId, canvasContext, agentBinding.mode]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="agent-chat-popup">
      {/* Toggle Button */}
      <button
        type="button"
        className={`agent-chat-toggle ${isOpen ? "is-open" : ""}`}
        onClick={() => setIsOpen((s) => !s)}
        aria-label={isOpen ? "Close agent chat" : "Open agent chat"}
        title={agentBinding.displayName}
      >
        {isOpen ? (
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
            <path d="M3 3l12 12M15 3L3 15" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        ) : (
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
            <path
              d="M9 1.5a6.5 6.5 0 0 1 6.5 6.5c0 3.59-2.91 6.5-6.5 6.5S2.5 11.59 2.5 8 5.41 1.5 9 1.5z"
              stroke="currentColor"
              strokeWidth="1.5"
            />
            <circle cx="9" cy="8" r="2" fill="currentColor" />
            <path d="M5 14.5l2-1.5h4l2 1.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        )}
      </button>

      {/* Chat Panel */}
      {isOpen && (
        <div className="agent-chat-panel">
          <div className="agent-chat-panel-header">
            <div className="agent-chat-panel-title">
              <span className="agent-dot" />
              <span>{agentBinding.displayName}</span>
            </div>
            <button
              type="button"
              className="agent-chat-panel-close"
              onClick={() => setIsOpen(false)}
              aria-label="Close"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M1 1l12 12M13 1L1 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </button>
          </div>

          <div className="agent-chat-panel-messages">
            {messages.map((msg, i) => (
              <div key={i} className={`chat-message ${msg.role}`}>
                {msg.content}
              </div>
            ))}
            {isLoading && (
              <div className="chat-message assistant is-loading">
                <span className="agent-chat-typing">
                  <span />
                  <span />
                  <span />
                </span>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <div className="chat-input-bar">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={`Ask ${agentBinding.displayName}...`}
              disabled={isLoading}
            />
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleSend}
              disabled={isLoading || !input.trim()}
              aria-label="Send"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M1 7h12M7 1l6 6-6 6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
