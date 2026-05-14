# Healthcare Dashboard Prep

This folder is the storage, refresh, and dashboard projection layer for the
healthcare experiments.

The goal is not to change the benchmark runners. The goal is to take the
current source-of-truth result JSON files in:

- `D:\code\agentic-memory\experiments\healthcare\results`

and turn them into tidy, dashboard-ready rows that are loaded into the
Hetzner-local Postgres database used by the private dashboard.

The live experiment and dashboard path is the Hetzner checkout at
`/root/agentic-memory`. Local Windows copies are useful for review, editing,
and backup, but they are not the canonical execution, scoring, or dashboard
load path. Do not use `m26-vm` for this workflow.

## Where the model answers are

For `Exp 3`, the model answers are in each result JSON under:

- `results[].result.raw_text`
  - the exact long string returned by the model
- `results[].result.parsed_json`
  - the structured answer extracted from the raw string

For the raw full-chart baseline, the main local file is:

- `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260422_211414.json`

The scored copy is:

- `D:\code\agentic-memory\experiments\healthcare\results\exp3_previsit_focus_20260422_211414_scored.json`

After normalization, those answer fields are flattened into:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\generated\model_answers.csv`

## What goes where

### Postgres

Use Postgres on the Hetzner VM for the live dashboard backend:

- one row per experiment run
- one row per retrieval task result
- one row per model answer
- JSONB columns for parsed answers, scores, usage, and raw metrics

The schema is:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\postgres_schema.sql`

The loader is:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\load_postgres.py`

### D1

`d1_schema.sql` remains a legacy/future portability sketch. The current
dashboard code does not read from D1 and the canonical refresh path does not
load D1. Treat Postgres as the live query store unless new code is added to
support D1 explicitly.

### R2

R2 is not part of the current refresh command. It remains a possible future
place for large or immutable artifacts such as:

- the raw experiment result JSON files
- CSV exports generated from those JSON files
- log captures
- chart snapshots or HTML reports

For the current private dashboard, raw result JSON, normalized CSVs, manifest
files, publish summaries, refresh summaries, source-chart indexes, and
collaborator comments stay VM-local under `experiments/healthcare/`.

## Result JSON shape

The current healthcare result files already have a stable shape:

- `metadata`
  - run identity and config
- `aggregate`
  - benchmark metrics and operational summaries
- `results`
  - one entry per task

Example fields you can expect:

- `metadata.experiment`
- `metadata.variant`
- `metadata.project_id`
- `aggregate.mrr`
- `aggregate.mean_latency_ms`
- `results[].task_id`
- `results[].reciprocal_rank`
- `results[].operational_metrics`

## Normalized outputs

The normalizer writes three tidy files:

- `runs.csv`
  - one row per result JSON file
- `task_results.csv`
  - one row per task result
- `model_answers.csv`
  - one row per LLM answer, including raw answer text, parsed JSON, tokens,
    latency, cost, score fields, and context metadata

It also writes:

- `manifest.json`
  - counts, discovered columns, and source file list

The refresh helper also writes:

- `refresh_summary.json`
  - staged result files, Exp 3 scoring actions, normalized manifest metadata,
    Postgres load counts, `INFO.md` metadata, and source-chart index metadata

The publish wrapper writes:

- `publish_summaries/publish_<timestamp>.json`
  - finished bundle metadata and the exact refresh command/output used during
    the handoff

## Canonical command

On the Hetzner experiment host, use the refresh helper as the canonical
post-run command. It scores new Exp 3 raw result bundles, regenerates normalized
CSV/manifest artifacts, loads Postgres, and writes
`generated/refresh_summary.json` for the dashboard Info page:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/refresh_dashboard.py
```

If a completed result bundle is outside the canonical results directory, stage
it and refresh in one command:

```bash
python3 experiments/healthcare/dashboard/refresh_dashboard.py \
  --result-file /path/to/completed_result.json
```

For the normal finished-result handoff on Hetzner, use the publish wrapper. It
validates that the bundle looks like a dashboard experiment result, delegates
the actual staging/normalization/Postgres work to `refresh_dashboard.py`, and
writes a durable publish summary under
`experiments/healthcare/dashboard/generated/publish_summaries/`:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/publish_result_bundle.py \
  --result-file experiments/healthcare/results/<completed_result>.json
```

If you only want to inspect the exact refresh command before running it:

```bash
python3 experiments/healthcare/dashboard/publish_result_bundle.py \
  --result-file experiments/healthcare/results/<completed_result>.json \
  --prepare-only
```

For local inspection without touching Postgres, use `--skip-db`. This is for
checking normalization behavior only; it is not a live dashboard refresh:

```powershell
python experiments/healthcare/dashboard/refresh_dashboard.py `
  --skip-db
```

## Hetzner Postgres import

On the Hetzner experiment VM, a practical local Postgres setup is:

```bash
docker run -d \
  --name healthcare-experiments-postgres \
  --restart unless-stopped \
  -e POSTGRES_DB=healthcare_experiments \
  -e POSTGRES_USER=healthcare \
  -e POSTGRES_PASSWORD=healthcare \
  -p 127.0.0.1:5432:5432 \
  -v healthcare_experiments_pgdata:/var/lib/postgresql/data \
  postgres:16
```

If you need to run the old manual pieces separately for debugging:

```bash
python -m pip install "psycopg[binary]"

python experiments/healthcare/dashboard/normalize_results.py \
  --results-dir experiments/healthcare/results \
  --output-dir experiments/healthcare/dashboard/generated

python experiments/healthcare/dashboard/load_postgres.py \
  --database-url postgresql://healthcare:healthcare@127.0.0.1:5432/healthcare_experiments \
  --input-dir experiments/healthcare/dashboard/generated
```

`load_postgres.py` applies `postgres_schema.sql`, deletes existing rows through
`experiment_runs`, and reloads the complete normalized projection. That delete
is intentional: scored artifacts can supersede raw artifacts, and stale rows
must disappear after a refresh.

Useful first queries:

```sql
SELECT run_id, experiment, context_arm, n_tasks, requested_model
FROM experiment_runs
ORDER BY imported_at DESC;

SELECT task_id, patient_id, context_arm, exp3_focus_score, total_tokens, latency_ms
FROM experiment_model_answers
ORDER BY exp3_focus_score NULLS FIRST
LIMIT 20;

SELECT task_id, parsed_json
FROM experiment_model_answers
WHERE run_id = 'exp3_previsit_focus_20260422_211414'
LIMIT 1;
```

## D1 schema sketch

The companion SQL stub is:

- `D:\code\agentic-memory\experiments\healthcare\dashboard\d1_schema.sql`

It defines three core tables:

- `experiment_runs`
- `experiment_task_results`
- `experiment_model_answers`

The exporter emits a few extra flattened metric columns too, so the schema is a
portable reference, not the active dashboard database contract.

## Why this exists now

This is meant to help with a future partner-facing dashboard without forcing us
to redesign the experiments themselves.

The benchmark runners still write JSON. This layer just makes those outputs easy
to ingest elsewhere.

## Web dashboard (API + UI)

The read-only dashboard that queries this Postgres database lives in
[`web/README.md`](web/README.md) (FastAPI on loopback, optional Cloudflare Tunnel).
