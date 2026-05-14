/**
 * Formatting helpers for benchmark metrics shown in the healthcare dashboard.
 *
 * The Exp 3 scorer stores values as fractions in the database. The UI renders
 * them as percentages where that is easier to read, while preserving raw
 * decimal values for compact tables that compare many rows.
 */

export function toNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

export function decimal(value: string | number | null | undefined, digits = 4): string {
  const numeric = toNumber(value);
  return numeric === null ? "-" : numeric.toFixed(digits);
}

export function percent(value: string | number | null | undefined, digits = 0): string {
  const numeric = toNumber(value);
  return numeric === null ? "-" : `${(numeric * 100).toFixed(digits)}%`;
}

export function integer(value: string | number | null | undefined): string {
  const numeric = toNumber(value);
  return numeric === null ? "-" : Math.round(numeric).toLocaleString();
}

export function milliseconds(value: string | number | null | undefined): string {
  const numeric = toNumber(value);
  return numeric === null ? "-" : `${Math.round(numeric).toLocaleString()} ms`;
}

export function primaryScore(row: {
  exp3_focus_score?: string | number | null;
  exp4_diagnostic_score?: string | number | null;
  avg_focus?: string | number | null;
  avg_diagnostic?: string | number | null;
}): string | number | null | undefined {
  return row.exp3_focus_score ?? row.exp4_diagnostic_score ?? row.avg_focus ?? row.avg_diagnostic;
}

export function primaryScoreLabel(experiment?: string | null): string {
  return experiment === "exp4_diagnostic_suggestion" ? "Diagnostic Score" : "Focus Score";
}

export const exp3MetricNotes = {
  focus:
    "Composite score: 40% future issue recall, 30% grounded evidence, 20% history recall, 10% parse success.",
  unsupported:
    "Current hallucination proxy. It is 1 - grounded evidence rate, based on lexical matching of supporting_chart_evidence against chart snapshot items.",
  future:
    "Share of deterministic future-window clinical targets that the model mentioned.",
  history:
    "Share of relevant pre-visit chart items that appeared in supporting evidence.",
  grounded:
    "Share of supporting evidence strings that lexically matched known chart evidence.",
};
