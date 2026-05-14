# Partner Email Draft — CDOTS / Credits / Sponsorship

**Audience:** research partner at UPenn CDOTS (Serper Research Group).
**Goal:** three specific asks in one short, skimmable email.
**Tone:** concrete, no fluff, respectful of their time. They're busy;
the email should be scannable in 60 seconds.

---

## Draft

> Subject: Quick logistics — agentic memory experiments, scale tier
>
> Hey [name],
>
> Quick update and three small asks so I can keep the synthetic-data
> experiments moving before we touch MIMIC.
>
> **Where things stand.** The agentic memory system is running end-to-end
> on a 2K-patient Synthea slice on my GCP VM. Two experiments are about
> to run against it: one on temporal-decay retrieval (does weighting
> older records lower actually improve MRR), one on multi-hop cohort
> reasoning (Cypher vs vector for "patients with A and B"). Both are
> small-N and directional on their own.
>
> To make the findings actually defensible, I want to run a scale ladder
> — 2K → 20K → 200K → 1M patients — so we can publish a scale-sensitivity
> curve rather than a single point. The 2K–200K tiers fit on my existing
> VM using Colab Pro as an embedding factory (Nemotron open-weights, no
> API costs). The 1M tier needs a bigger Neo4j host — ~500 GB disk for a
> concentrated 2–3 day run.
>
> Three asks, in increasing order of lift:
>
> 1. **Do you or CDOTS already have Google Cloud or AWS research credits
>    we could draw from for the 1M tier?** Even $200–300 of credits is
>    enough for the one-shot VM I'd need.
>
> 2. **Would CDOTS's AWS footprint plausibly host a short-lived Neo4j
>    instance next to Databricks for the 1M run?** I'm asking about
>    feasibility, not scheduling — if the answer is "sure, in principle"
>    I'll work out timing with whoever runs that infra. The upside is
>    that this run prototypes the exact pipeline that would eventually
>    ingest MIMIC or Penn EHR data inside CDOTS, so the work isn't
>    throwaway.
>
> 3. **If both of those are no: would you be willing to file a Google
>    Cloud Research Credits or AWS Cloud Credit for Research application
>    under your name, using your Penn email?** Neither program takes
>    applications from unaffiliated researchers, so it has to come from
>    you — but I've already written every narrative section of the
>    application (project description, goals, methodology, resource
>    request, timeline, expected outputs). You'd fill in your
>    identity / affiliation / department fields, paste the rest,
>    submit. Realistically 15–20 minutes of your time. I have the draft
>    ready.
>
> Timeline on my side: I want to have Phases 0–3 (the 2K and 20K tiers)
> done in the next week or two, so the partner conversation you were
> planning to have before MIMIC happens with real numbers in hand.
>
> No rush on replying — even a "option 3, send me the draft" one-liner
> is plenty.
>
> Thanks,
> [your name]

---

## Notes for sending

- Keep it this short. Do not add context about the system architecture
  unless they ask. They already know what you're building.
- The three-ask structure is deliberate: it lets them answer whichever
  is easiest, and option 3 is explicitly low-lift so the email rarely
  comes back as a flat "no, too busy."
- If they reply with option 3, send them the pre-filled application
  draft (`gcp-research-credits-draft.md`) — do not make them ask for
  it. The draft is already written as his submission, not yours; he
  only needs to fill in identity fields.
- If they reply with option 2, follow up in a separate thread to get
  connected to whoever runs CDOTS infra. Do not try to scope the infra
  question inside the original reply; it'll stall.

## What to have ready before sending

- Confirm the group name spelling: "Serper Research Group" /
  "Center for Data, Outcomes, & Team Science (CDOTS)".
- Confirm their preferred institutional email (not just the public
  Penn Med page email, which may go to a shared inbox).
- Have the GCP draft (`gcp-research-credits-draft.md`) ready to paste,
  so option 3 turns into a same-day deliverable instead of a follow-up
  round-trip.
