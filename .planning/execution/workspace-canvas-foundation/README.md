# Workspace Canvas Foundation Wave

Wave ID: `w-workspace-canvas-foundation`
Status: active local feature wave
Scope: workspace-canvas foundation for the current first-party React canvas and
workspace backend.

**Verified update:** 2026-05-07. Older wording in this wave called the feature
"tldraw-first"; the current branch uses an owned React canvas under
`packages/am-dashboard/src/features/workspace/canvas/`. Keep tldraw references
as historical/research context unless licensing and product direction are
explicitly reopened.

Why this wave is separate:

- the main execution registry in `.planning/execution/` is currently dedicated to
  the active OpenClaw hosted-beta wave
- repurposing that registry would corrupt the existing phase tracker
- this feature needs its own contract lock, ownership map, and handoff path

Wave goal:

- maintain and extend the workspace-canvas system with:
  - note-backed canvas objects
  - stable connector semantics
  - manual-first ingest contracts
  - a desktop-shell `/api/workspace/*` proxy path into `am-server`
  - first-party canvas UI and graph visualization in `packages/am-dashboard`

Execution rules:

1. Contract and shared schemas are orchestrator-owned until stable.
2. No parallel code threads should touch shared workspace models or routes until
   this wave's backend contract is landed.
3. Every implementation task writes a handoff under:
   `.planning/execution/handoffs/w-workspace-canvas-foundation/`
4. Merge gates for this wave are defined in `tasks.json`.
