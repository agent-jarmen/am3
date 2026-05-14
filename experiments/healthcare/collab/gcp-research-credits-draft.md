# GCP Research Credits Application Draft

**Program:** Google Cloud Research Credits (formerly Google Cloud for
Researchers). Current program page:
<https://edu.google.com/programs/credits/research>.

**What this file is:** every narrative section of the application,
pre-written in first person so it reads as the partner's own submission.
Only the personal / institutional fields are left blank — those are
things only he can fill in (name, title, email, department, PI status,
any internal grant references).

Paste-ready. The same text is reused with small swaps for AWS Cloud
Credit for Research (notes at the bottom).

---

## Project title

Scale-Validity Evaluation of Graph-Native Agentic Memory for Clinical
Decision Support

---

## Short description (≤100 words)

This project evaluates an agentic memory system that combines a Neo4j
knowledge graph with a temporal-claims store to let language-model
agents reason over clinical timelines with time-aware retrieval and
multi-hop structural queries. The credits fund the scale-validity
phase: re-running two evaluation experiments at corpus sizes from
2,000 up to 1,000,000 synthetic patients (Synthea FHIR) to produce a
scale-sensitivity curve. Results determine whether the pipeline is
ready to apply to MIMIC-III/IV and, subsequently, de-identified Penn
Medicine EHR data within our group's existing research infrastructure.

---

## Research goals

1. Quantify how temporal-decay retrieval (records weighted by recency
   via half-life-based scoring) compares to flat vector similarity for
   clinical recall tasks, and measure how that advantage scales with
   corpus size.
2. Quantify how multi-hop graph queries over a clinical knowledge
   graph compare to pure vector retrieval on cohort-identification
   tasks ("patients with condition A and medication B who underwent
   procedure C"), and measure how that advantage scales with corpus
   size.
3. Produce a reproducible scale-sensitivity curve (MRR / F1 vs N) so
   our group can make an informed go / no-go decision before applying
   the same pipeline to MIMIC and, eventually, Penn Medicine EHR data
   inside our existing clinical research environment.

---

## Methodology

- **Data:** Synthea synthetic FHIR bundles at four corpus sizes:
  2K, 20K, 200K, and 1M patients. Synthea is a closed-world dataset,
  which allows ground-truth QA to be derived directly from the source
  records.
- **System components:**
  - Neo4j 5.x knowledge graph with vector indexes (2048-dim embeddings).
  - A temporal-claims store (SpacetimeDB) for time-keyed patient
    records and decay-weighted retrieval.
  - An open-weights Nemotron embedding model running on GPU for all
    record vectorisation, chosen for reproducibility and to avoid
    per-call API costs at scale.
- **Evaluation protocol:** ground-truth QA generated directly from the
  Synthea FHIR data; experiments score retrieval using MRR, Hits@K,
  Precision, Recall, and F1 against the ground truth.
- **Scale ladder:** each tier runs the identical experiment; the
  comparison across tiers is the scale-sensitivity curve. Smaller
  tiers (2K, 20K, 200K) run on pre-existing infrastructure; only the
  1M tier requires Google Cloud resources.
- **Query-first ingestion:** to separately control corpus size vs index
  density, QA tasks are pre-generated, the referenced patient set is
  identified, and the corpus is padded with sampled distractor patients.
  Both "patients ingested" and "effective index density" are reported,
  which we disclose as an explicit methodology detail.

---

## Why Google Cloud specifically

- **Disk capacity.** The 1M-patient tier requires ~500 GB of Neo4j
  storage plus working space, which is well within GCP
  persistent-disk quotas and pricing.
- **GPU availability.** The Nemotron embedding pass benefits from a
  mid-tier GPU (T4 / L4 / A100). GCP's on-demand GPU availability is
  sufficient without committing to long-lived reservations.
- **Parity with downstream work.** Validating the pipeline on GCP
  first, prior to replatforming onto our group's existing cloud
  environment for the MIMIC stage, provides a second-cloud
  reproducibility check that will strengthen the eventual clinical
  writeup.
- **Integration with existing tooling.** Small-tier embedding work is
  already running on Colab (GCP). Co-locating the storage tier on GCP
  for the scale run keeps the pipeline contiguous and avoids
  cross-cloud egress costs.

---

## Resource request

The full scale experiment is a short, concentrated run rather than a
long-lived deployment. We estimate:

| Resource | Size | Duration | Notes |
|---|---|---|---|
| Compute Engine VM | n2-standard-8 (8 vCPU, 32 GB RAM) | ~5 days | Hosts Neo4j and orchestration. |
| Persistent SSD | 600 GB | ~5 days | Neo4j data, indexes, and workspace. |
| GPU (final sweep) | 1× L4 | ~4 hours | Optional; most embedding runs on Colab. |
| Egress | ≤100 GB | — | Results and checkpoints. |

Estimated total cost at GCP on-demand pricing: **$200–350 USD** for a
one-shot run, with the VM torn down immediately afterwards. We request
**$500 in GCP credits** to cover the run plus approximately $150 of
contingency for a retry if the first pass exposes a pipeline bug,
which is a realistic risk at this scale of data on first end-to-end
run.

(If the application asks for a preferred dollar figure, $500 is a small
enough request to approve quickly and large enough to cover the
scenario. Adjust if desired.)

---

## Timeline

- **Weeks 1–2:** Run tiers 2K and 20K on existing infrastructure.
  No Google Cloud usage. Establishes directional findings and
  validates the embedding pipeline.
- **Week 3:** Run tier 200K on existing infrastructure. Produces the
  first real scale curve (three points).
- **Week 4:** If the scale curve warrants it, run tier 1M **on the
  Google Cloud credits requested here**. This is the specific run the
  credits fund. The VM is torn down the same week.
- **Week 5:** Writeup and internal review. Decision on whether to
  proceed to MIMIC evaluation.

---

## Expected outputs

1. Reproducible evaluation harness (open-source GitHub repository)
   producing the full scale-sensitivity curve from Synthea FHIR data.
2. A short research note (preprint or institutional writeup)
   documenting the scale-sensitivity findings, intended as the
   feasibility basis for a subsequent MIMIC and eventual Penn Medicine
   EHR study.
3. Open release of the ingestion notebook and embedding pipeline so
   other groups can rerun the experiments on their own synthetic
   cohorts.

---

## Future use of Google Cloud (if asked on the form)

If the scale-validity results support proceeding to real clinical data,
the natural next stage is to replatform onto our group's existing
clinical cloud environment for the MIMIC evaluation. Google Cloud
continues to be attractive for reproducibility replications, small-N
follow-up studies, and public-dataset extensions of the same pipeline.
A follow-up credit request would be proportional to the specific
next-stage experiment and submitted separately.

---

## Notes on filing (internal — delete before submitting)

- Keep the project title identical across the application, the
  public GitHub README, and any eventual writeup. Mismatches in the
  title are the most common trigger for manual review.
- Use the institutional email (`@pennmedicine.upenn.edu` or
  `@upenn.edu`) on the form, not a personal one, even if this
  conversation happened over personal email. Reviewers do a surface
  check that the email domain matches the claimed institution.
- The technical collaborator (independent researcher, outside Penn)
  does not need to appear in applicant information. Mention them once
  in the methodology or acknowledgements if a field exists; otherwise
  leave them out of the form and keep them in the project repository
  attribution.
- If the form asks about prior Google Cloud usage, list the existing
  Colab Pro usage for embedding runs.
- If the form asks about IRB status, the Synthea portion is synthetic
  data and does not require IRB review. MIMIC and Penn EHR stages
  would require their own IRB approvals before they begin.

---

## AWS Cloud Credit for Research — delta from this draft

AWS's program uses a similar structure. To reuse this draft as an AWS
application:

- Replace "Google Cloud" / "GCP" with "AWS" in the "Why Google Cloud
  specifically" and "Resource request" sections.
- Equivalent AWS resources: EC2 `m6i.2xlarge`, 600 GB `gp3` EBS,
  optional `g5.xlarge` for the GPU sweep. Cost range is comparable.
- AWS expects a short combined project narrative. The "Research goals"
  and "Methodology" sections above can be merged into one block
  without other changes.
- AWS explicitly supports follow-up credit requests against the same
  project after an initial writeup is produced. Worth noting in the
  "Future use" section for AWS submissions.
- AWS also asks about data-sharing plans. The "Expected outputs"
  section already covers this; point reviewers there.
