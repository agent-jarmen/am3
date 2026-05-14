• chart_snapshot
    > is the compact, curated patient record at the
snapshot date. It has the main pre-visit facts: conditions, active
  meds, recent observations, recent encounters, and procedures. This
  is the “oracle compact chart” baseline context.

  full_raw_chart is the larger patient record up to the snapshot
  date, closer to what the model would see if we dumped the EHR-
  style structured history instead of curating it. It includes
  broader conditions, meds, encounters, procedures, and
  observations.

  gold_key is the deterministic answer key used for scoring. It is
  built from what happens after the snapshot date inside the future
