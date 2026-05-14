# Exp 4 Candidate Mining Report

- Project: `synthea-scale-mid-fhirfix`
- Slice size per offset: `3000` condition rows
- Offsets scanned: `0, 10000, 20000, 30000, 40000, 50000, 60000, 70000`
- Total condition rows inspected: `24000`
- Follow-up window: `60` days
- Accepted candidates: `416`

## Reject Reasons

- `insufficient_prior_context`: 10433
- `insufficient_anchor_visit_context`: 4682
- `insufficient_followup_evidence`: 4058
- `not_first_occurrence`: 2291
- `diagnosis_example_cap`: 1439
- `vague_or_administrative_condition`: 681

## Top Diagnosis Families

- Coronary Heart Disease: 5
- Acute bronchitis (disorder): 5
- Fracture of rib: 5
- Viral sinusitis (disorder): 5
- Acute viral pharyngitis (disorder): 5
- Fracture subluxation of wrist: 5
- Polyp of colon: 5
- Miscarriage in first trimester: 5
- Tubal pregnancy: 5
- Suspected lung cancer (situation): 5
- Otitis media: 5
- Appendicitis: 5
- History of appendectomy: 5
- Non-small cell lung cancer (disorder): 5
- Pneumonia: 5
- Miscarriage in second trimester: 5
- Chronic sinusitis (disorder): 5
- Acute allergic reaction: 5
- Acute bacterial sinusitis (disorder): 5
- Closed fracture of hip: 5
- Pathological fracture due to osteoporosis (disorder): 5
- Child attention deficit disorder: 5
- Non-small cell carcinoma of lung, TNM stage 4 (disorder): 5
- Escherichia coli urinary tract infection: 5
- Streptococcal sore throat (disorder): 5
- Rupture of patellar tendon: 5
- Perennial allergic rhinitis: 5
- Sinusitis (disorder): 5
- Overlapping malignant neoplasm of colon: 5
- Fetus with chromosomal abnormality: 5
- Antepartum eclampsia: 5
- Non-small cell carcinoma of lung, TNM stage 3 (disorder): 5
- Fracture of ankle: 5
- Non-small cell carcinoma of lung, TNM stage 1 (disorder): 5
- Cystitis: 5
- Atopic dermatitis: 5
- Sprain of ankle: 5
- Recurrent rectal polyp: 5
- Concussion with no loss of consciousness: 5
- Malignant tumor of colon: 5
- Concussion with loss of consciousness: 5
- Laceration of forearm: 5
- Fracture of clavicle: 5
- Facial laceration: 5
- Blighted ovum: 5
- Sprain of wrist: 5
- Fracture of forearm: 5
- Childhood asthma: 5
- Laceration of thigh: 5
- Preeclampsia: 5

## Highest-Ranked Examples

- `2013-11-05` Diabetic renal disease (disorder) (patient `2146dc18`, prior=68, same_day=22, future=21, score=64.0)
- `2017-02-17` Diabetic renal disease (disorder) (patient `55441754`, prior=57, same_day=21, future=23, score=64.0)
- `2014-03-08` Cardiac Arrest (patient `0ef38235`, prior=71, same_day=8, future=20, score=59.0)
- `2014-03-08` History of cardiac arrest (situation) (patient `0ef38235`, prior=71, same_day=8, future=20, score=59.0)
- `2015-10-04` Pulmonary emphysema (disorder) (patient `2a131581`, prior=81, same_day=18, future=17, score=58.75)
- `2012-03-26` Polyp of colon (patient `24da6eb6`, prior=38, same_day=7, future=19, score=55.3)
- `2012-06-21` Facial laceration (patient `26bdd389`, prior=40, same_day=5, future=20, score=55.25)
- `2014-02-07` Stroke (patient `38233b2c`, prior=56, same_day=5, future=20, score=55.25)
- `2012-06-21` Fracture of clavicle (patient `5115af9b`, prior=32, same_day=7, future=20, score=54.95)
- `2012-06-29` Facial laceration (patient `85ebf470`, prior=53, same_day=4, future=20, score=54.0)
- `2017-03-24` Osteoporosis (disorder) (patient `2f8a29d5`, prior=105, same_day=9, future=16, score=53.25)
- `2012-06-22` Sprain of wrist (patient `75753191`, prior=81, same_day=3, future=28, score=52.75)
- `2012-06-26` First degree burn (patient `d25faecb`, prior=48, same_day=3, future=21, score=52.75)
- `2015-06-02` Small cell carcinoma of lung (disorder) (patient `0cbe79f9`, prior=42, same_day=3, future=23, score=52.75)
- `2013-12-16` Laceration of hand (patient `17a6a926`, prior=56, same_day=4, future=19, score=52.25)

## Interpretation

This report identifies viable anchors only. It does not prove clinical realism,
and it does not create final Exp 4 tasks. Before task generation, review the
diagnosis families for whether the same-day Synthea rows look like a plausible
complaint/diagnostic visit rather than only post-diagnosis administrative coding.
