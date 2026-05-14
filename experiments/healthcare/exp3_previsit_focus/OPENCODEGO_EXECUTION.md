# Exp 3 OpenCode Go Execution Notes

This file records the concrete model-execution contract for `Exp 3`.

The goal is to keep the answer-model path boring and reproducible so the
benchmark is about chart context quality, not provider chaos.

## Chosen path

Use the OpenCode Go API directly from Python.

Do not make the local `opencode` CLI a runtime dependency for the benchmark
runner.

## Why API over CLI

- direct API calls are easier to test and retry deterministically
- the API returns usage and cost metadata we want to preserve in results
- the local Windows `opencode` CLI currently has multiple installs and unstable
  plugin/bootstrap behavior, which is not a good dependency for benchmark runs

The CLI can still be used manually for exploratory prompting, but not as the
canonical experiment execution path.

## Endpoint

- base URL:
  - `https://opencode.ai/zen/go/v1/chat/completions`
- initial model:
  - `kimi-k2.6`

The live smoke checks for this plan returned model strings like:

- `moonshotai/kimi-k2.6-20260420`

so the result logger should store both:

- requested model id
- provider-returned resolved model id

## Credential handling

Current local healthcare env:

- `D:\code\agentic-memory\experiments\healthcare\.env`

stores:

- `OPENCODEGO_API_KEY`

as a comma-separated pair of keys in one env var.

Implementation requirements:

- split on commas
- trim whitespace
- strip wrapping quotes
- ignore empty items
- rotate across keys for requests or retries
- never log raw keys
- log a safe key slot label like `key_1` / `key_2`

## Remote runtime requirement

As of the latest smoke check, the healthcare OpenCode env was not present on
the Hetzner experiment box under:

- `/root/agentic-memory/experiments/healthcare/.env`

Before remote `Exp 3` runs:

- sync the healthcare `.env`, or
- inject equivalent secrets via the remote process environment

## Request contract

Use one fixed context packet per task for `Exp 3 v1`.

The runner should:

- build the chart context packet
- send one request
- parse one structured answer

It should not allow iterative patient-data retrieval in v1.

## Reasoning settings

Live smoke findings:

- unconstrained Kimi K2.6 can spend the whole completion budget on reasoning
  and return no final answer text
- `reasoning_effort = "low"` returned valid content
- `reasoning_effort = "none"` also returned valid content and zero reasoning
  tokens

Initial benchmark default:

- `reasoning_effort = "low"`

Possible later baseline:

- `reasoning_effort = "none"`

Do not compare retrieval arms while also varying reasoning mode.

## Output budget

Do not use a tiny completion cap for `Exp 3`.

The runner should allocate enough output budget for:

- visit priorities
- evidence items
- follow-up questions
- review items
- brief summary

If output truncation appears in smoke runs, increase output budget before
blaming retrieval quality.

## Metrics to capture per request

- `latency_ms`
- `requested_model`
- `resolved_model`
- `reasoning_effort`
- `finish_reason`
- `input_tokens`
- `output_tokens`
- `total_tokens`
- `reasoning_tokens`
- `estimated_cost_usd`
- `key_slot`

If the provider returns detailed cost fields, preserve them in the raw result
artifact even if the summary tables only use the total estimate.

## Minimal smoke gate before full implementation

Before we trust the runner:

1. send a tiny structured-output prompt and confirm parseable JSON
2. confirm `usage` is present
3. confirm resolved model id is recorded
4. confirm both key slots work
5. confirm the remote experiment environment has credentials
