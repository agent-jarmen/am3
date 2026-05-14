import { useMemo, useState } from "react";

/**
 * Pretty-prints JSON for score/usage/parsed panels. Malformed values fall back
 * to ``String(value)`` so the UI never crashes on odd DB rows.
 */
export function JsonBlock({ value, title }: { value: unknown; title?: string }) {
  const [copied, setCopied] = useState(false);

  const text = useMemo(() => {
    if (value === null || value === undefined) {
      return String(value);
    }
    if (typeof value === "string") {
      try {
        const parsed = JSON.parse(value) as unknown;
        return JSON.stringify(parsed, null, 2);
      } catch {
        return value;
      }
    }
    try {
      return JSON.stringify(value, null, 2);
    } catch {
      return String(value);
    }
  }, [value]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* ignore */
    }
  };

  return (
    <div>
      {title ? (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: "0.75rem",
          }}
        >
          <h3 style={{ margin: 0, fontSize: "0.85rem", fontWeight: 600, color: "var(--text-secondary)" }}>
            {title}
          </h3>
          <button
            onClick={handleCopy}
            style={{
              fontSize: "0.7rem",
              padding: "0.2rem 0.5rem",
              background: "var(--bg-hover)",
              border: "1px solid var(--border-default)",
              borderRadius: "var(--radius-sm)",
              color: copied ? "var(--success)" : "var(--text-tertiary)",
              cursor: "pointer",
              fontFamily: "var(--font-mono)",
            }}
          >
            {copied ? "COPIED" : "COPY"}
          </button>
        </div>
      ) : null}
      <pre className="json-block" role="region" aria-label={title ?? "json"}>
        {text}
      </pre>
    </div>
  );
}
