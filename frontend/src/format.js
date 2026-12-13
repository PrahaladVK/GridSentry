// Number formatting and small statistics shared by the pages.

export const GOOD = "#0a9f74";
export const BAD = "#c23b2c";

/** `value` to `digits` places, or a dash when there is no value. */
export const fixed = (value, digits = 2, suffix = "") => (value == null ? "—" : `${value.toFixed(digits)}${suffix}`);

/** Like `fixed`, with a + in front of positive numbers. */
export const signed = (value, digits = 1, suffix = "") =>
  value == null ? "—" : `${value > 0 ? "+" : ""}${value.toFixed(digits)}${suffix}`;

/** Mean of `key` over the rows that have it, or null if none do. */
export function average(rows, key) {
  const values = rows.map((r) => r[key]).filter((v) => v != null);
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
}

/** How much lower `rmse` is than the baseline, in percent. */
export const improvementPct = (rmse, baselineRmse) =>
  baselineRmse ? ((baselineRmse - rmse) / baselineRmse) * 100 : null;
