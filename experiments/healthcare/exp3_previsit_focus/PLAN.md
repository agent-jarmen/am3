# Exp 3 Plan — Pre-Visit Clinical Focus

This file turns the existing `Exp 3` idea into the next concrete execution
target after the current `Exp 2` writeup.

## Goal

Build a benchmark that asks:

- given the chart state available before a visit, what should the clinician
  focus on, ask about, or prioritize?

The point is not exact diagnosis.

The point is:

- prioritization
- chart review quality
- grounded synthesis
- usefulness in a realistic primary-care or follow-up workflow

## Why This Should Happen Next

`Exp 2` is now in a good place for structured retrieval comparison.

But `Exp 2` is still a retrieval benchmark.

`Exp 3` is the natural next move because it can show where the system starts to
look clinically useful:

- visit prep
- issue prioritization
- pulling the right history forward
- tying recommendations to concrete chart evidence

## Recommended Benchmark Shape

### Snapshot boundary

For each task:

- choose a target encounter
- freeze the chart at the start of that encounter
- only expose data available at or before that moment

### Input package

The model should receive a structured chart packet that includes:

- conditions up to the snapshot date
- active medications
- recent observations
- recent encounters
- recent procedures

### Prompt shape

Use one fixed prompt structure closer to a clinician-assistant workflow:

- `Based on all information available before this visit, if you were preparing the clinician for this patient, what should they focus on, what matters most, and is there anything the clinician or patient may have forgotten or missed that should be brought up?`

### Output contract

Require a structured answer with:

- visit priorities
- why each item matters
- supporting chart evidence
- follow-up questions
- suggested review items or workup checks
- likely forgotten or missed items
- a brief summary

## Model Execution Logistics

`Exp 3` should use the OpenCode Go API directly instead of the local
`opencode` CLI.

Why this is the safer benchmark path:

- the API is OpenAI-compatible and easy to call deterministically from Python
- the API returns stable telemetry like usage and cost details
- the local Windows `opencode` CLI currently has multiple installs and
  plugin/bootstrap instability, which is acceptable for manual use but not a
  good benchmark dependency

### Fixed answer-model path

Use:

- provider path: `OpenCode Go API`
- model: `kimi-k2.6`
- endpoint:
  - `https://opencode.ai/zen/go/v1/chat/completions`

### Key handling

The healthcare experiment env currently stores:

- `OPENCODEGO_API_KEY`

as a comma-separated list of two keys in one env var. The runner should:

- parse that env var into multiple keys
- trim quotes and whitespace
- rotate keys across requests or retries
- log which key slot was used, but never log the raw key

Do not assume a normal single-env-var provider SDK will parse this correctly on
its own.

### Response-shape findings from live smoke tests

The current Go/Kimi path does return:

- `usage.prompt_tokens`
- `usage.completion_tokens`
- `usage.total_tokens`
- `usage.completion_tokens_details.reasoning_tokens`
- `usage.cost_details.*`

This is enough to support the operational metrics we want for `Exp 3`.

### Reasoning control

Important behavior:

- if Kimi K2.6 is left unconstrained, it can spend the whole completion budget
  on reasoning and return no final answer text

For the benchmark runner, start with:

- `reasoning_effort = "low"`

and give the model enough output budget for the structured response.

If we need a cheaper deterministic baseline later, test:

- `reasoning_effort = "none"`

but do not mix reasoning modes inside the same benchmark comparison.

### One-shot benchmark contract

`Exp 3 v1` remains a fixed-context benchmark:

- retrieval happens once
- the model receives one chart context packet
- the model cannot ask for more patient data

This is deliberate. If the model can make more retrieval calls, then we are no
longer isolating retrieval quality plus synthesis quality in a clean way.

The tool-using or iterative version should be treated as a separate follow-on
experiment, not mixed into the first baseline.

### Deployment blocker to resolve before implementation

The OpenCode healthcare env exists locally at:

- `D:\code\agentic-memory\experiments\healthcare\.env`

but was not present on the Hetzner experiment box during the latest smoke
check under:

- `/root/agentic-memory/experiments/healthcare/.env`

Before we run `Exp 3` remotely, we need to explicitly sync or inject the
OpenCode Go credentials there.

## Retrieval Arms

Keep the answer model fixed.

Vary only the retrieval/context pipeline.

Recommended first arm set:

- `snapshot_only`
  - naive chart packet without retrieval ranking
- `vector_only`
  - vector-selected context
- `graph_only`
  - graph-selected context
- `graph_temporal`
  - graph-selected context with temporal filtering or ranking
- `graph_vector_temporal`
  - hybrid context with the full retrieval stack

Unlike the current `Exp 2` cohort benchmark, temporal should be part of the
first `Exp 3` comparison because visit prep is much more sensitive to recency,
state at the visit, and chronology.

## Ground Truth Strategy

The answer key should come from what happened shortly after the visit.

Recommended future window:

- `30` days after the target encounter

Answer-key fields:

- future diagnoses
- future medications started
- future procedures
- notable future observations
- preexisting chart items that were clearly relevant

## Scoring

Start with automatic scoring first.

Primary metrics:

- future issue recall
- relevant-history recall
- grounded evidence rate
- hallucination rate

Composite metric:

- `exp3_focus_score`

## Implementation Order

1. define the task schema
2. add deterministic task generation to `qa_generator.py`
3. build a small OpenCode Go API wrapper with key rotation and telemetry
4. write a small `exp3_previsit_focus.py` runner
5. build a fixed structured-output answer contract
6. run a small smoke subset first
7. only then scale the task set

## Immediate Files To Touch Next

- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`
- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`
- `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus.py`
- optionally:
  - `D:\code\agentic-memory\experiments\healthcare\clinical_reasoning_runner.py`
- reference execution notes:
  - `D:\code\agentic-memory\experiments\healthcare\exp3_previsit_focus\OPENCODEGO_EXECUTION.md`

## Remaining Open Decisions

- whether the first `Exp 3` pass should use all encounters or only a filtered
  subset with richer follow-up signal
- whether to include a small clinician-review subset from the start
- whether `reasoning_effort = "low"` is clearly better than `"none"` on the
  smoke set once the runner exists
