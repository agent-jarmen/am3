# Exp 1 Design Notes

## Purpose

`Exp 1` tests temporal retrieval behavior, not generic vector search.

The control is:

- `flat_no_decay`

The comparison variants are:

- `decay_24h`
- `decay_168h`
- `decay_720h`

## What `flat_no_decay` Means

`flat_no_decay` is **not** pure text search.

It is still:

- the same temporal bridge
- the same temporal graph
- the same retrieval procedure
- the same seeded patient-centric retrieval path

The only thing disabled is meaningful recency weighting by setting a
practically infinite half-life.

So the core question is:

- does temporal decay improve ranking inside the temporal retriever?

## Data Flow

1. load deterministic task JSON
2. seed retrieval with the patient id from the task
3. call `TemporalBridge.retrieve(...)`
4. extract diagnosis or medication candidates from the bridge payload
5. score against the deterministic answer key

## Important Files

- `D:\code\agentic-memory\experiments\healthcare\exp1_temporal_decay.py`
- `D:\code\agentic-memory\experiments\healthcare\eval_runner.py`
- `D:\code\agentic-memory\experiments\healthcare\qa_generator.py`
- `D:\code\agentic-memory\src\agentic_memory\temporal\bridge.py`

## Known Benchmark Caveat

This experiment does **not** prove the full memory system is better than all
alternatives.

It only proves or disproves whether temporal weighting helps within the
temporal retrieval subsystem.
