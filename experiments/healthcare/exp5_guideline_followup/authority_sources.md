# Exp 5 Authority Source Inventory

This document records source candidates for the Exp 5 guideline-grounded
follow-up benchmark. It is not a final medical rule set. The purpose is to make
later rule selection explicit, citable, and reviewable.

## Source Selection Rules

Use sources that are:

- authoritative and stable enough to cite
- public or institutionally accessible under reviewable terms
- specific enough to convert into computable trigger criteria
- appropriate for primary-care follow-up, visit prep, or panel review

Avoid sources that are:

- vague summaries with no recommendation provenance
- paywalled-only references as runtime model context
- broad clinical handbooks that cannot be mapped to explicit rule nodes
- alert families that merely duplicate commodity EHR/CDS behavior

## Primary Source Candidates

### USPSTF Recommendations

- URL: https://www.uspreventiveservicestaskforce.org/uspstf/recommendation-topics/uspstf-a-and-b-recommendations
- Best use: preventive services and screening recommendations.
- Exp 5 fit: medium.
- Notes: Good for patient-set precision/recall tasks, but many rules may be
  simple age/risk reminders already supported by EHR health-maintenance modules.
  Use only when the task also requires messy chart evidence, risk-factor
  extraction, or traceability.

### NICE Guidance

- URL: https://www.nice.org.uk/guidance
- Best use: condition-specific and care-pathway recommendations.
- Exp 5 fit: high for citable care gaps and follow-up logic.
- Notes: NICE pages are structured and citable. They are useful for
  guideline-grounded tasks when the rule can be converted into target
  population, triggers, exclusions, and action.

### ADA Standards of Care in Diabetes

- URL: https://professional.diabetes.org/standards-of-care/practice-guidelines-resources
- Best use: diabetes diagnosis/management/follow-up standards.
- Exp 5 fit: high.
- Notes: Particularly useful for longitudinal tasks involving diabetes,
  abnormal glucose/A1c observations, blood pressure/lipid comorbidity, kidney
  monitoring, medication exposure, and missing follow-up.

### ACC/AHA Chronic Coronary Disease Guideline

- URL: https://www.acc.org/guidelines/guidelines/2023/07/20/12/34/chronic-coronary-disease
- Best use: chronic coronary disease management.
- Exp 5 fit: high for coronary disease plus medication/follow-up gaps.
- Notes: Good candidate for multi-hop chart logic such as condition history,
  current medication list, statin exposure, angina therapies, and follow-up
  planning.

### NHLBI Asthma Management Guidelines

- URL: https://www.nhlbi.nih.gov/resources/2020-focused-updates-asthma-management-guidelines
- Best use: asthma management updates.
- Exp 5 fit: medium.
- Notes: Use for asthma/wheezing patterns only if Synthea has enough repeated
  encounter/medication structure to make the task more than a single diagnosis
  lookup.

### CDC Immunization Schedules

- URL: https://www.cdc.gov/vaccines/hcp/imz-schedules/adult-age.html
- Best use: vaccination schedule reminders.
- Exp 5 fit: low-to-medium.
- Notes: Useful as a baseline/comparison rule family, but avoid making this the
  headline task because commodity EHRs often already support vaccine reminders.

## Initial Rule Families To Review

### Diabetes Follow-Up Gap

- Candidate authority: ADA Standards of Care.
- Chart trigger: diabetes or prediabetes condition plus abnormal glucose/A1c
  observation pattern.
- Reasoning requirement: condition + repeated observations + missing follow-up
  observation/procedure/medication response inside a time window.
- Why it may be useful: more longitudinal than an age-only reminder.

### Coronary Disease Medication Gap

- Candidate authority: ACC/AHA chronic coronary disease guidance.
- Chart trigger: coronary heart disease/chronic coronary disease diagnosis.
- Reasoning requirement: diagnosis + medication history + absence of expected
  lipid/statin-related management evidence.
- Why it may be useful: tests graph condition-to-medication reasoning and
  chart-trace explainability.

### Asthma Control / Follow-Up Signal

- Candidate authority: NHLBI asthma guidance.
- Chart trigger: asthma diagnosis plus repeated respiratory encounters or
  rescue-medication-like patterns.
- Reasoning requirement: longitudinal pattern detection, not a single encounter.
- Why it may be useful: tests whether graph+temporal retrieval surfaces repeated
  pattern evidence.

### Medication Monitoring Gap

- Candidate authority: depends on medication class; likely needs a focused
  source per rule.
- Chart trigger: exposure to medication class that requires monitoring.
- Reasoning requirement: medication exposure + missing lab/visit follow-up.
- Why it may be useful: high-value multi-hop benchmark if source and Synthea
  evidence are both available.

## UpToDate / Paid Reference Position

UpToDate or similar paid references should not be directly used as runtime model
context unless licensing explicitly permits it. A clinician partner can still use
UpToDate as a human gold-standard review source: for example, verifying that a
system answer is consistent with the relevant UpToDate article and then
documenting that agreement as clinician-reviewed validation.

## Next Review Questions

- Which 2-3 rule families are medically meaningful and present in Synthea?
- Which rules are too close to commodity EHR reminders?
- Which sources can be represented as compact rule nodes without scraping large
  copyrighted clinical text?
- Which outputs need clinician review before being shown to a research partner?
