# Deployment Notes For This Checkout

This file is a local deployment note, not the canonical Agentic Memory release
runbook. It was audited against the current checkout on 2026-05-07.

Canonical public/backend deployment documentation still lives outside this
owned scope, primarily under `docs/` and deploy-specific files. Use this file
only to avoid mistaking old scratch commands for a current end-to-end runbook.

## What Is Current In This Repo

- Backend app source lives under `src/am_server`.
- Desktop/workspace shell source lives under `desktop_shell`.
- The dashboard source lives under `packages/am-dashboard`.
- `packages/am-dashboard` builds directly into `desktop_shell/static`.
- Public MCP edge Worker config lives under `deploy/cloudflare-public-edge`.
- Systemd and personal-backend deployment examples live under `deploy/systemd`
  and `deploy/sprites`.

## Local Build/Run Sequence

Use this sequence when validating the local desktop/workspace runtime from this
checkout:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm install
npm run build --workspace packages/am-dashboard
```

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
$env:PYTHONPATH="D:\code\agentic-memory\agentic-memory-obsidian-clone\src"
python -m am_server.server
```

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
$env:PYTHONPATH="D:\code\agentic-memory\agentic-memory-obsidian-clone\src"
python -m desktop_shell --backend-url http://127.0.0.1:8765 --host 127.0.0.1 --port 3030
```

Open:

```text
http://127.0.0.1:3030/
http://127.0.0.1:3030/?app=workspace&canvas=1
```

## Public Edge Worker

The current Worker package has these scripts:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone\deploy\cloudflare-public-edge
npm install
npm run check
npm run deploy
```

The checked-in Worker variables currently point at:

```text
BACKEND_ORIGIN=https://backend.agentmemorylabs.com
PUBLIC_BASE_URL=https://mcp.agentmemorylabs.com
```

Do not treat this file as proof that those production services are currently
healthy. Verify production with live health checks before making that claim.

## Stale Scratch Notes Removed

The previous contents were scratch commands for deploying hosted account pages
and a separate `agent-memory-labs-frontend` Vercel project from another checkout.
Those commands referenced broad `git add` paths and production VM operations
that are not owned by this documentation task and were not verified here.
