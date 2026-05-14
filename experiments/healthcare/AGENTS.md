# Healthcare Experiments Agent Notes

This directory owns the Synthea healthcare benchmark work and the private
experiments dashboard.

## Dashboard Info Contract

The dashboard's human-readable experiment write-up lives at:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\INFO.md`

On the Hetzner experiment host, the live path is:

- `/root/agentic-memory/experiments/healthcare/dashboard/INFO.md`

The dashboard reads this file through `/api/info` and renders it read-only on
the `Info` page. The browser does not edit `INFO.md`.

## Dashboard Refresh Contract

After a real experiment bundle finishes, refresh the live dashboard on Hetzner
with the helper instead of manually normalizing CSVs or loading Postgres:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/publish_result_bundle.py \
  --result-file experiments/healthcare/results/<completed_result>.json
```

If you need to debug the lower-level refresh step directly, use:

```bash
python3 experiments/healthcare/dashboard/refresh_dashboard.py \
  --result-file /path/to/completed_result.json
```

The publish wrapper validates the result bundle, delegates staging and refresh
to `refresh_dashboard.py`, and writes
`dashboard/generated/publish_summaries/publish_<timestamp>.json`. The refresh
helper is responsible for scoring unscored Exp 3 outputs, regenerating
`dashboard/generated/manifest.json`, loading the Hetzner-local Postgres
dashboard tables, and writing `dashboard/generated/refresh_summary.json`.
The dashboard `/api/info` endpoint returns both the editable `INFO.md` content
and the generated refresh metadata so the Info page can show whether the
visible data is current.

## When To Update INFO.md

Update `dashboard/INFO.md` whenever important experiment meaning changes,
including:

- experiment purpose, design, or method changes
- new, renamed, removed, or reinterpreted experiment arms
- new task families or answer-key changes
- changes to scoring, metrics, or success criteria
- major interpretation changes after a run
- planned experiments moving into implementation
- caveats that affect how collaborators should read dashboard results

Prefer updating `INFO.md` in the same commit as the code/doc change that
changes the experiment meaning. If that is not practical, make a follow-up
commit before handing off.

## Comments Are Not Canonical Docs

The dashboard comment panel stores collaborator comments separately in a
VM-local JSONL file under `experiments/healthcare/dashboard/generated/`.
Those notes are useful for ideas and review, but they do not replace the
canonical write-up in `INFO.md`.

Do not commit generated comment JSONL, result JSON, scored JSON, or dashboard
CSV outputs unless the user explicitly asks for a small fixture to be versioned.
