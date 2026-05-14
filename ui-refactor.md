# UI Refactor Note

This is a temporary critique/status note for the workspace UI, not an
operational runbook and not a source of truth for package commands.

Audited against the current checkout on 2026-05-07:

- The current UI source is under
  `D:\code\agentic-memory\agentic-memory-obsidian-clone\packages\am-dashboard`.
- The workspace surface is implemented in
  `packages/am-dashboard/src/features/workspace`.
- The first-party workspace shell is selected with `?app=workspace`.
- Full canvas mode is selected with `canvas=1`.
- The current canvas implementation is the custom
  `WorkspaceInfiniteCanvas.tsx`, not a tldraw dependency.
- Vite builds the dashboard into
  `D:\code\agentic-memory\agentic-memory-obsidian-clone\desktop_shell\static`.

## Current Design Follow-Up Items

- Keep the workspace surface dense and utility-focused rather than landing-page
  sized.
- Keep the main header, workspace panel, note store, and canvas content aligned
  to a single container rhythm.
- Reserve amber/accent color for active or primary actions, not passive labels.
- Keep board actions and note actions grouped separately so wrapping does not
  produce orphaned controls.
- Keep input labels visually close to their fields.

## Verification Commands

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run typecheck --workspace packages/am-dashboard
npm run test --workspace packages/am-dashboard
```

For a browser check, run the desktop shell and Vite dev server, then open:

```text
http://127.0.0.1:5173/?app=workspace&canvas=1
```
