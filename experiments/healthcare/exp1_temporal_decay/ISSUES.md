I've read the Exp 1 code, the supporting design docs, the task fixture, the temporal PPR procedure itself, and the three most recent result runs (`exp1_flat_no_decay`, `exp1_decay_24h`, `exp1_decay_168h` on 325 tasks of `synthea-scale-mid-fhirfix`). Below is a grounded critique followed by concrete proposals.

---

## 1. What Exp 1 actually measures today

From `experiments/healthcare/exp1_temporal_decay/DESIGN.md` and the script itself: for each task, seed the temporal bridge with the patient, call `TemporalBridge.retrieve(...)` with one of four half-lives (`flat_no_decay=1e9`, `24h`, `168h`, `720h`), filter returned edges to `DIAGNOSED_WITH`/`HAS_CONDITION`/`PRESCRIBED`, extract `object_name`, and score via MRR / Hits@1 / Hits@3 against a deterministic ground truth.

```68:73:experiments/healthcare/exp1_temporal_decay.py
_HALF_LIFE_VARIANTS: list[tuple[str, float]] = [
    ("flat_no_decay", 1e9),
    ("decay_24h", 24.0),
    ("decay_168h", 168.0),
    ("decay_720h", 720.0),
]
```

## 2. Critical flaws, with evidence

### 2.1 The decay curve cannot actually fire on ground-truth edges (structural)

`temporalDistanceMicros` returns **0** whenever the query time falls inside the edge's validity interval:

```35:47:packages/am-temporal-kg/src/lib/time.ts
export const temporalDistanceMicros = (
  queryUs: bigint,
  startUs: bigint,
  endUs?: bigint,
): number => {
  if (queryUs < startUs) {
    return Number(startUs - queryUs);
  }
  if (endUs !== undefined && queryUs > endUs) {
    return Number(queryUs - endUs);
  }
  return 0;
};
```

Which feeds directly into:

```102:107:packages/am-temporal-kg/src/procedures/retrieve.ts
const temporalDistance = temporalDistanceMicros(asOfUs, edge.validFromUs, edge.validToUs ?? undefined);
const temporalWeight = Math.pow(2, -temporalDistance / Math.max(halfLifeMicros, 1));
const transitionWeight = Math.max(
  1e-9,
  edge.confidence * edge.relevance * temporalWeight / (1 + edge.contradictionCount),
);
```

Now look at how the tasks pick ground truth:

```423:443:experiments/healthcare/qa_generator.py
active = [c for c in conditions if not c.get("STOP")]
if active:
    most_recent = max(active, key=lambda c: c["START"])
    ...
```

```446:466:experiments/healthcare/qa_generator.py
active_meds = [
    m for m in meds
    if m["START"] <= as_of_date
    and (not m.get("STOP") or m["STOP"] >= as_of_date)
]
```

Both ground-truth rules **deliberately** pick facts whose validity interval contains `as_of_date`. So for every correct edge `temporalDistance = 0 → temporalWeight = 2^0 = 1.0`, regardless of whether half-life is 24h or 720h. The "temporal decay" hypothesis can only fire on **closed-interval** edges, but those are exactly the competitors you want the model to demote, not the answers. In short: decay is structurally neutralized on the positive class.

### 2.2 `decay_24h` and `decay_168h` are byte-identical (empirical)

A 7× change in half-life changes exactly zero rankings across 325 tasks:

| variant | MRR | Hits@1 | Hits@3 |
|---|---:|---:|---:|
| flat_no_decay | 0.4869 | 0.4123 | 0.5354 |
| decay_24h | 0.4536 | 0.3815 | 0.4985 |
| decay_168h | 0.4536 | 0.3815 | 0.4985 |

I diff'd the per-task outputs — 0/325 tasks differ between 24h and 168h. Combined with 2.1, this isn't surprising, it's a direct consequence: when the positive class has weight 1 and the competing active class also has weight 1, PPR on those edges is invariant to half-life.

Worse, `flat_no_decay` *beats* the decay variants. That's not a win for flat — it's because decay pushes historical closed-interval edges far below the seed's active edges, starving the top-K of the few `DIAGNOSED_WITH`/`PRESCRIBED` objects the filter looks for.

### 2.3 ~37% of tasks return zero matching candidates even in the best variant

```
candidate count (flat_no_decay): {0: 120, 1: 51, 2: 51, 3: 38, 4: 31, 5: 15, ...}
```

120/325 tasks retrieve no `DIAGNOSED_WITH`/`HAS_CONDITION`/`PRESCRIBED` candidate at all. We're scoring MRR on a retriever that is returning 20 edges of which mean **1.84** match the predicate filter. That means we're essentially measuring *whether the right predicate family happened to sneak into the top-20 of a PPR over the whole neighborhood*, not whether temporal decay ranks it correctly.

### 2.4 The scorer confuses single-answer rank with multi-answer recall

```126:137:experiments/healthcare/eval_runner.py
gt_lower = {g.lower() for g in ground_truth if g}
retrieved_lower = [r.lower() for r in retrieved]

rr = 0.0
for rank, item in enumerate(retrieved_lower, start=1):
    if item in gt_lower:
        rr = 1.0 / rank
        break

hits_1 = bool(retrieved_lower[:1]) and (retrieved_lower[0] in gt_lower)
hits_3 = any(item in gt_lower for item in retrieved_lower[:3])
```

For `temporal_active_medications`, ground truth is a *set* (up to 18 meds per patient — I counted), but MRR/Hits@K are single-point metrics. In the results, for active meds `MRR == Hits@1 == Hits@3 == 0.5833`, which is a fingerprint of "first match wins, set structure ignored". This category should be scored with Precision/Recall/F1 over the full retrieved set, not MRR. The scorer *does* compute Precision/Recall/F1 but doesn't report them in the aggregate or the hypothesis check.

### 2.5 Predicate filter is a brittle proxy for correctness

```76:79:experiments/healthcare/exp1_temporal_decay.py
_CONDITION_PREDICATES = {"DIAGNOSED_WITH", "HAS_CONDITION"}
_MEDICATION_PREDICATES = {"PRESCRIBED"}
```

If the temporal store uses different predicate strings in different ingestion eras (and it does — there's `HAS_CONDITION` in one place and `DIAGNOSED_WITH` in another), a silent relabeling during backfill would make every score drop to zero with no user-facing signal. There's no preflight check that the expected predicates are actually present for the `project_id`.

### 2.6 Only one snapshot date for 325 tasks

```
as_of_date distribution in task fixture: {'2017-01-01': 325}
```

Every task is anchored to the same wall-clock date. Any temporal-retrieval property that depends on the *relative distance* between query time and event time gets collapsed into a single observation of that distance per patient. You cannot draw a decay-vs-snapshot-age curve from this fixture — which is the most interesting chart Exp 1 could produce.

### 2.7 "Temporal recency" task is ambiguous and uses a permissive anchor

The task asks for "the most recent active condition", defined as the condition with the **latest START date among never-stopped conditions**. But the retriever is anchored at `ground_truth_date` of that winning condition (see `_resolve_task_as_of_us`), not at `as_of_date` (2017-01-01):

```155:162:experiments/healthcare/exp1_temporal_decay.py
if category == "temporal_recency":
    anchor = parse_as_of_to_micros(task.get("ground_truth_date"))
    if anchor is not None:
        return anchor, "ground_truth_date"
```

This makes the task self-fulfilling: we anchor the retriever at the ground-truth event's own `START`, so its validity interval includes the anchor trivially, temporal distance is 0, and decay cannot penalize it. But competing conditions with START dates far before or after the anchor now *do* get penalized. That hides decay failures and inflates results for the "right" variant relative to a truly externally-timed query.

### 2.8 No external baseline

Exp 1 is "temporal PPR vs temporal PPR with decay disabled". Every variant shares:
- the same bridge
- the same SpacetimeDB graph (only edges with the labeled predicates survive filtering)
- the same patient-centric seed
- the same PPR procedure

A reader cannot tell from Exp 1 whether the temporal retriever beats, say, *a patient-scoped SQL/Cypher "newest active row" lookup*. The current "success criterion" (does any decay variant beat the flat variant?) is a weaker claim than the one the experiment's name implies.

### 2.9 Latency is huge and undifferentiated

Mean 3.8 s, p95 4.3 s, max 21.4 s per retrieval, and that's before answer synthesis. The breakdown tells us where the time goes:
- `resolve_seeds_ms`: ~36 ms
- `procedure_ms`: ~2664 ms
- `hydrate_ms`: ~1107 ms

The hydrate step costs ~29% of each call and only produces 20 edges. Temporal PPR over the whole project graph for a single-patient seed is overkill — we're paying hospital-scale retrieval cost to answer a question that's local to one patient.

---

## 3. Low-cost improvements that keep the Exp 1 frame

If we just want Exp 1 to be honest and interpretable without a full redesign:

1. **Force decay to be exercisable.** Generate tasks where the ground truth has a real `valid_to` that precedes the query time, e.g., "which *prior* medication did the patient take during 2014–2015?" or "which condition was active on 2012-07-01 that is no longer active?". Competing answers should include other closed-interval facts in the same family. Only then will the half-life curve actually separate variants.
2. **Fix the anchor policy.** For recency tasks, anchor `as_of_us` at `snapshot_date` (e.g., 2017-01-01), not at the ground-truth event itself. The current anchor is a methodological tell.
3. **Sweep snapshot dates.** Generate tasks at e.g., 2010, 2013, 2016, 2019 and report MRR per (snapshot, half-life) cell. A decay-vs-age heatmap is the single most publishable artifact Exp 1 could produce.
4. **Report set metrics for the multi-answer category.** In `aggregate_temporal_results`, break out `temporal_active_medications` into Precision/Recall/F1, and cap the retrieval at a meaningful K (e.g., 10) for set scoring. The hypothesis check at the bottom of the script should also evaluate F1 for that category separately.
5. **Preflight the predicate filter.** Before the 4 variants run, execute one query per category with the ground-truth patient and assert that at least one expected-predicate edge is returned. Fail fast on 0. This alone would have caught the 37% zero-candidate population before we logged four runs.
6. **Drop `decay_24h`.** The 24h half-life is clinically meaningless for longitudinal chart data; it effectively turns every closed-interval edge into floating-point underflow. Replace with `decay_30d`, `decay_180d`, `decay_365d`, `decay_3y`.
7. **Add a non-PPR baseline arm.** A trivial "latest matching edge for this patient by `valid_from`" SQL-like lookup is the honest control. If temporal PPR doesn't beat it, PPR isn't earning its latency.

Each of the above is a change to `qa_generator.py`, `exp1_temporal_decay.py`, and `eval_runner.py` — no architecture work.

---

## 4. A better experiment design for the temporal component

The problem statement worth testing is not "does decay improve ranking of a patient's current facts" — a patient-scoped "newest row" SQL query answers that almost perfectly. The interesting problem is **temporally correct retrieval under ambiguity**: "when the same clinical concept appears multiple times in a patient's timeline, can the retrieval layer return the version that is correct at the query's reference time?". Call this **Exp 1' — Time-Sliced Fact Retrieval**.

### 4.1 Core idea

For each patient, identify facts whose validity interval **does not contain the current wall-clock** (the default retrieval anchor), so the decay curve actually bites. Build query/answer pairs at multiple `as_of` times, including times **inside** the closed interval, **before it**, and **after it**. The gold answer changes with `as_of`.

Good candidate generation rules (all derivable from the corrected export):

- **Supersession pairs** — a medication that starts after a previous medication in the same ATC class ends. The two share semantic similarity but differ in validity. Query: "what oral hypoglycemic was the patient on as of 2013-09-01?" — the answer depends on which interval overlaps 2013-09-01.
- **Recurring/resolved conditions** — Synthea repeats concepts (sinusitis, UTIs, etc.) as separate condition rows with distinct START/STOP. Query: "when was the most recent sinusitis episode as of 2008?" — the answer is one specific row, and other rows of the same description are the distractors by design.
- **Regimen changes** — statin A → statin B, ACEi → ARB swaps. Query: "what was the patient taking for hypertension at the time of their stroke (STOP_date)?" — anchors the query at a third event's date, not at the meds themselves.
- **First-occurrence vs most-recent-occurrence** — same concept, two reasonable answers depending on semantic intent. This tests whether the retriever returns the interval matching the query text, not just "a" matching interval.

### 4.2 Design principles the current Exp 1 violates

- **The correct answer must be different at different `as_of` times.** If the gold doesn't change when the clock moves, the test cannot distinguish temporal reasoning from any other kind of retrieval.
- **Distractors must be same-family, different-time.** If every distractor is a different concept, vector similarity already separates them; the graph + temporal stack isn't earning its cost.
- **Queries should not name the answer's predicate or date.** The current "What medications was patient X taking on {as_of}" is fine; "What was the most recent active condition" leaks "active" and "recent" into the query, which we then also use to pick the gold — partial circularity.
- **Anchor must come from the query text or a scenario event, never from the answer's own `START`.**

### 4.3 Task schema

```json
{
  "id": "EXP1P-T0001",
  "patient_id": "uuid",
  "category": "temporal_supersession",
  "concept_family": "oral_hypoglycemic",
  "as_of_date": "2013-09-01",
  "anchor_source": "scenario_date",
  "query": "Which oral diabetes medication was this patient on as of 2013-09-01?",
  "ground_truth": {
    "predicate": "PRESCRIBED",
    "description": "Metformin hydrochloride 500 MG Oral Tablet",
    "valid_from": "2013-07-12",
    "valid_to": "2014-02-03"
  },
  "distractors_same_family": [
    {"description": "Metformin hydrochloride 1000 MG Oral Tablet",
     "valid_from": "2015-08-11", "valid_to": null, "relation": "later_regimen"},
    {"description": "Glipizide 5 MG Oral Tablet",
     "valid_from": "2011-03-02", "valid_to": "2013-06-30", "relation": "earlier_regimen"}
  ],
  "notes": "Gold must overlap as_of_date; distractors are same-family prescriptions in non-overlapping intervals."
}
```

### 4.4 Scoring

- **Primary metric: time-sliced Hits@1** — did the top-1 retrieved edge's (description, interval) overlap `as_of_date` and match the target family?
- **Temporal-discrimination MRR** — rank only among same-family candidates; ignore unrelated predicates so the score reflects ordering quality rather than predicate-filter survival rate.
- **Interval-aware precision@K** — at K=5, what fraction of returned same-family facts actually overlap `as_of`?
- **Temporal error** (diagnostic) — if the system picks the wrong fact, report `|as_of - midpoint(picked.valid)|` in days. A spread over the test set shows whether failures are "close misses" or "decades off".
- **Operational metrics** as already captured (latency, candidates, edge counts). Add `fraction_of_retrieved_in_family` and `fraction_of_retrieved_that_overlaps_asof` — these two alone tell you whether wins came from the temporal layer or from the predicate filter.

### 4.5 Arms to compare (held constant: seed, patient scope, K, concept family)

To isolate the temporal component from the rest of the retrieval stack:

| arm | graph | vector | temporal weighting | purpose |
|---|---|---|---|---|
| `sql_latest_overlap` | patient-scoped SQL lookup | no | interval-overlap hard filter | honest baseline — do we even need PPR? |
| `graph_only` | Cypher on `DIAGNOSED_WITH`/`PRESCRIBED` | no | none | structural retrieval floor |
| `vector_only` | no | query embedding vs memory embeddings | none | semantic retrieval floor |
| `graph+vector` | yes | yes | none | hybrid floor without temporal |
| `graph+vector+temporal_soft` | yes | yes | PPR decay (sweep half-life) | current temporal PPR, but now on tasks where decay can fire |
| `graph+vector+temporal_hard` | yes | yes | hard overlap filter + decay tie-break | "interval overlap is a constraint, not a soft signal" |

Sweep half-lives (`30d`, `90d`, `180d`, `365d`, `3y`) and snapshot dates (`2008`, `2012`, `2016`, `2020`). Report the heatmap; the claim becomes "temporal weighting beats non-temporal by X on temporally ambiguous retrieval, across this range of snapshot ages and half-lives", which is scientifically meaningful and defensible.

### 4.6 What this gives us that today's Exp 1 doesn't

- A regime where temporal decay **can actually matter** by construction, so zero or small deltas become interpretable rather than structurally predetermined.
- A **half-life sweep** that reveals a curve instead of three coincident numbers.
- An **external baseline** (SQL interval-overlap lookup) that forces the retrieval stack to earn its complexity.
- A metric suite (time-sliced Hits@1, temporal error in days) that **can diagnose failure modes** rather than collapsing everything into MRR.
- Tasks that stress what agentic memory should be uniquely good at: semantic + structural + temporal triangulation, not just "newest row for this patient".

### 4.7 Keep today's Exp 1 as a component sanity check

Rename the current Exp 1 to `exp1a_active_fact_lookup` and reframe it as what it actually measures: a sanity check that the predicate filter and patient-seeded PPR produce non-empty candidate lists on active facts. Its purpose is operational-metric diagnostics, not an end-to-end claim about temporal retrieval. The new **Exp 1' / time-sliced** becomes the *temporal retrieval* benchmark.

---

## 5. Recommended execution order

1. Add the time-sliced task generator to `qa_generator.py` (supersession + recurring + regimen change + first-vs-recent families). ~1 day.
2. Add the SQL/Cypher `sql_latest_overlap` baseline arm — no ML, just a Neo4j query. ~0.5 day.
3. Extend `eval_runner.py` with time-sliced Hits@1, interval-overlap precision, and temporal error; break out per-category aggregates. ~0.5 day.
4. Rerun with arms × half-lives × snapshot dates on the `synthea-scale-mid-fhirfix` graph. The current runtime (~3.8 s/task) means ~1k-task × 6-arm × 5-halflife × 4-snapshot ≈ 27 hours; use smaller strata first.
5. Once the new heatmap is stable, deprecate `decay_24h`, rename Exp 1 components per §4.7, and update `exp1_temporal_decay/DESIGN.md` accordingly.

If you want, I can prototype (1) and (2) against the existing `qa_generator` and `eval_runner` shape so the new fixture slots cleanly into your current runner.