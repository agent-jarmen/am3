# am-dashboard

React/Vite dashboard for the Agentic Memory workspace.

This is the frontend for an **Obsidian-inspired** knowledge environment: Markdown notes, infinite canvas, graph view, and git-backed vault. See the full product guide at `../../docs/WORKSPACE_PRODUCT_GUIDE.md`.

## Dev server against live backend

Start the desktop shell (proxies to live backend):

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m desktop_shell `
  --backend-url https://ladybug-binjk.sprites.app `
  --backend-api-key <sprite-api-key> `
  --port 3030
```

**Key:** This must be the real sprite API key for `ladybug-binjk.sprites.app`. Do not use `dev-key` from `.env` — the hosted backend will reject it with 401.

In another terminal, start Vite:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run dev --workspace am-dashboard
```

Open `http://127.0.0.1:5173/?app=workspace` for the workspace shell.

**Canvas mode:** `http://127.0.0.1:5173/?app=workspace&canvas=1`

**Draw mode (Excalidraw):** `http://127.0.0.1:5173/?app=workspace&draw=1`

**Tip:** You can also pass the API key via environment variable instead of CLI flag:
```powershell
$env:AM_SERVER_API_KEY="<sprite-api-key>"
```

## Build

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run build --workspace am-dashboard
```

Output goes to `desktop_shell/static/`.

## Build output

The build writes directly to `../../desktop_shell/static/` (configured in `vite.config.ts`). The desktop shell serves these static files at `http://127.0.0.1:3030`.

## Local backend

If you need to run the full stack locally:

```powershell
# 1. Start local backend
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m am_server.server

# 2. Start shell
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m desktop_shell --backend-url http://127.0.0.1:8765 --port 3030

# 3. Start Vite
npm run dev --workspace am-dashboard
```
