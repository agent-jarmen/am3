import { Fragment, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, apiGet, apiPost, type InfoComment } from "../api/client";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { SkeletonCard } from "../components/Skeleton";

type InfoResponse = {
  path: string;
  markdown: string;
  manifest: {
    generated_at?: string;
    run_count?: number;
    task_count?: number;
    model_answer_count?: number;
    experiments?: string[];
    context_arms?: string[];
    source_files?: string[];
  } | null;
  refresh_summary: {
    refreshed_at?: string;
    skip_db?: boolean;
    db_load_counts?: Record<string, number> | null;
    staged_result_files?: Array<Record<string, unknown>>;
    scored_result_files?: string[];
    info_md?: Record<string, unknown>;
    source_chart_index?: Record<string, unknown>;
  } | null;
};

type MarkdownBlock =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "code"; text: string };

function parseMarkdown(markdown: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  let paragraph: string[] = [];
  let listItems: string[] = [];
  let codeLines: string[] = [];
  let inCode = false;

  function flushParagraph() {
    if (paragraph.length) {
      blocks.push({ kind: "paragraph", text: paragraph.join(" ") });
      paragraph = [];
    }
  }

  function flushList() {
    if (listItems.length) {
      blocks.push({ kind: "list", items: listItems });
      listItems = [];
    }
  }

  for (const line of lines) {
    if (line.trim().startsWith("```")) {
      if (inCode) {
        blocks.push({ kind: "code", text: codeLines.join("\n") });
        codeLines = [];
        inCode = false;
      } else {
        flushParagraph();
        flushList();
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeLines.push(line);
      continue;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      flushParagraph();
      flushList();
      continue;
    }

    const heading = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (heading) {
      flushParagraph();
      flushList();
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
      continue;
    }

    if (trimmed.startsWith("- ")) {
      flushParagraph();
      listItems.push(trimmed.slice(2));
      continue;
    }

    flushList();
    paragraph.push(trimmed);
  }

  flushParagraph();
  flushList();
  if (codeLines.length) {
    blocks.push({ kind: "code", text: codeLines.join("\n") });
  }
  return blocks;
}

function inlineMarkdown(text: string) {
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={`${part}-${index}`}>{part.slice(1, -1)}</code>;
    }
    return <Fragment key={`${part}-${index}`}>{part}</Fragment>;
  });
}

function MarkdownView({ markdown }: { markdown: string }) {
  const blocks = parseMarkdown(markdown);
  return (
    <article className="info-markdown">
      {blocks.map((block, index) => {
        if (block.kind === "heading") {
          const HeadingTag = `h${Math.min(block.level, 4)}` as "h1" | "h2" | "h3" | "h4";
          return <HeadingTag key={`${block.text}-${index}`}>{inlineMarkdown(block.text)}</HeadingTag>;
        }
        if (block.kind === "list") {
          return (
            <ul key={`list-${index}`}>
              {block.items.map((item) => (
                <li key={item}>{inlineMarkdown(item)}</li>
              ))}
            </ul>
          );
        }
        if (block.kind === "code") {
          return <pre key={`code-${index}`}><code>{block.text}</code></pre>;
        }
        return <p key={`${block.text}-${index}`}>{inlineMarkdown(block.text)}</p>;
      })}
    </article>
  );
}

function DashboardRefreshSummary({ info }: { info: InfoResponse }) {
  const manifest = info.manifest;
  const refresh = info.refresh_summary;
  return (
    <Card>
      <CardHeader title="Dashboard Data Refresh" />
      {!manifest && !refresh ? (
        <p className="muted" style={{ margin: 0 }}>
          No generated manifest or refresh summary is available yet. Run the Hetzner refresh helper after a result bundle completes.
        </p>
      ) : (
        <>
          <div className="metric-row">
            <div className="metric-item">
              <span className="label">last refresh</span>
              <span className="value">{refresh?.refreshed_at ?? manifest?.generated_at ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">runs</span>
              <span className="value">{manifest?.run_count ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">task rows</span>
              <span className="value">{manifest?.task_count ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">model answers</span>
              <span className="value">{manifest?.model_answer_count ?? "—"}</span>
            </div>
            <div className="metric-item">
              <span className="label">db load</span>
              <span className="value">{refresh?.skip_db ? "skipped" : refresh?.db_load_counts ? "loaded" : "unknown"}</span>
            </div>
            <div className="metric-item">
              <span className="label">source chart patients</span>
              <span className="value">{String(refresh?.source_chart_index?.patient_count ?? "—")}</span>
            </div>
          </div>
          <p className="muted">
            Experiments: {(manifest?.experiments ?? []).join(", ") || "—"}. Context arms: {(manifest?.context_arms ?? []).join(", ") || "—"}.
          </p>
          <p className="muted">
            Source files: {manifest?.source_files?.length ?? 0}. Newly scored this refresh: {refresh?.scored_result_files?.length ?? 0}.
            Staged result bundles: {refresh?.staged_result_files?.length ?? 0}.
          </p>
        </>
      )}
    </Card>
  );
}

export default function InfoPage() {
  const [info, setInfo] = useState<InfoResponse | null>(null);
  const [comments, setComments] = useState<InfoComment[] | null>(null);
  const [author, setAuthor] = useState(() => window.localStorage.getItem("dashboard-comment-author") ?? "");
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [commentError, setCommentError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [data, commentRows] = await Promise.all([
          apiGet<InfoResponse>("/info"),
          apiGet<InfoComment[]>("/info/comments"),
        ]);
        if (!cancelled) {
          setInfo(data);
          setComments(commentRows);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setInfo(null);
          setComments(null);
          setError(e instanceof ApiError ? e.body ?? e.message : String(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!comment.trim()) {
      setCommentError("Add a comment before submitting.");
      return;
    }
    setSubmitting(true);
    setCommentError(null);
    try {
      const saved = await apiPost<InfoComment>("/info/comments", {
        author: author.trim() || "Anonymous",
        comment: comment.trim(),
      });
      window.localStorage.setItem("dashboard-comment-author", author.trim());
      setComments((current) => [saved, ...(current ?? [])]);
      setComment("");
    } catch (e) {
      setCommentError(e instanceof ApiError ? e.body ?? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  if (error) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Experiment Info" description="Editable experiment design notes." />
        <div className="error-panel" role="alert">Could not load INFO.md: {error}</div>
      </div>
    );
  }

  if (!info || comments === null) {
    return (
      <div className="animate-fade-in">
        <PageHeader title="Experiment Info" description="Editable experiment design notes." />
        <SkeletonCard header lines={8} />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Experiment Info"
        description="Purpose, design, methods, status, and caveats for current and planned healthcare experiments."
      />
      <div className="info-layout">
        <Card glow>
          <CardHeader title="INFO.md" />
          <p className="muted" style={{ marginTop: 0 }}>
            Source: <code>{info.path}</code>. This write-up is read-only in the dashboard;
            edit the repo file directly and refresh this page to update it.
          </p>
          <MarkdownView markdown={info.markdown} />
        </Card>

        <aside className="info-comments-panel">
          <DashboardRefreshSummary info={info} />

          <Card>
            <CardHeader title="Collaborator Comments" />
            <p className="muted" style={{ marginTop: 0 }}>
              Add ideas, corrections, or follow-up notes here without modifying INFO.md.
            </p>
            <form className="comment-form" onSubmit={submitComment}>
              <label>
                Name
                <input
                  value={author}
                  maxLength={80}
                  onChange={(event) => setAuthor(event.target.value)}
                  placeholder="Your name"
                />
              </label>
              <label>
                Comment / idea
                <textarea
                  value={comment}
                  maxLength={2000}
                  rows={6}
                  onChange={(event) => setComment(event.target.value)}
                  placeholder="Add an experiment note, caveat, or follow-up idea..."
                />
              </label>
              {commentError ? <div className="error-panel">{commentError}</div> : null}
              <button type="submit" disabled={submitting}>
                {submitting ? "Saving..." : "Add comment"}
              </button>
            </form>
          </Card>

          <div className="comment-list">
            {comments.length === 0 ? (
              <Card>
                <p className="muted" style={{ margin: 0 }}>No comments yet.</p>
              </Card>
            ) : (
              comments.map((row) => (
                <Card key={row.id} className="comment-card">
                  <div className="comment-meta">
                    <strong>{row.author || "Anonymous"}</strong>
                    <span>{row.created_at ? row.created_at.slice(0, 19).replace("T", " ") : ""}</span>
                  </div>
                  <p>{row.comment}</p>
                </Card>
              ))
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
