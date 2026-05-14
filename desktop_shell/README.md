# Desktop Shell

Serves the dashboard and proxies `/api/*` to a backend.

The workspace UI is **Obsidian-inspired**: Markdown notes as atomic knowledge units, an infinite canvas for spatial arrangement, a graph view for visualizing relationships, and a git-backed local vault. See the full product guide at `../docs/WORKSPACE_PRODUCT_GUIDE.md`.

## Run against live backend

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m desktop_shell `
  --backend-url https://ladybug-binjk.sprites.app `
  --backend-api-key <sprite-api-key> `
  --port 3030
```

**Key:** This must be the real sprite API key for `ladybug-binjk.sprites.app`. Do not use `dev-key` from `.env` — the hosted backend will reject it with 401.

Open `http://127.0.0.1:3030/?app=workspace`

## Dev server (hot reload)

Keep the shell running, then in another terminal:

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run dev --workspace am-dashboard
```

Open `http://127.0.0.1:5173/?app=workspace`

## Build

```powershell
cd D:\code\agentic-memory\agentic-memory-obsidian-clone
npm run build --workspace am-dashboard
```

Output goes to `desktop_shell/static/`.

## Local backend

If you need to run the full stack locally instead:

```powershell
# 1. Start local backend
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m am_server.server

# 2. Start shell against localhost
$env:PYTHONPATH="src"
.\.venv-obsidian\Scripts\python.exe -m desktop_shell --backend-url http://127.0.0.1:8765 --port 3030
```
