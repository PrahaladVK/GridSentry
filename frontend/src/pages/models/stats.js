// Summaries the Model Lab computes from the training runs, benchmark and anomaly evaluation.

import { average, improvementPct } from "../../format";

export const HORIZONS = ["1h", "24h", "7d"];
export const METRICS = ["rmse", "mse", "mae", "mape", "r2", "adj_r2"];
const CHART_RUNS = 12;

export const MODEL_LABELS = {
  persistence: "Persistence (last value)",
  arima: "ARIMA(2,0,1)",
  svr: "SVR (RBF)",
  lightgbm: "LightGBM",
  xgboost: "XGBoost",
  gru: "GRU",
  ensemble: "GRU + XGBoost ensemble",
};
const MODEL_ORDER = Object.keys(MODEL_LABELS);

/** The last few runs, oldest first, for the RMSE bar chart. */
export function chartRows(runs) {
  return [...runs]
    .reverse()
    .slice(-CHART_RUNS)
    .map((r) => ({
      version: r.version.replace("v", "").slice(4, 12), // MMDDhhmm from vYYYYMMDDhhmmss
      "Ensemble RMSE": r.rmse,
      "Baseline RMSE": r.baseline_rmse,
    }));
}

/** Average 1-hour metrics over the newest run per floor, to compare with the base paper. */
export function hourlyAverages(runs) {
  const newestPerFloor = {};
  for (const r of runs) {
    if (r.horizon === "1h" && !newestPerFloor[r.floor]) newestPerFloor[r.floor] = r;
  }
  const hourly = Object.values(newestPerFloor);
  return Object.fromEntries(METRICS.map((m) => [m, average(hourly, m)]));
}

export function averageImprovement(runs) {
  const gains = runs.filter((r) => r.baseline_rmse).map((r) => improvementPct(r.rmse, r.baseline_rmse));
  return gains.length ? gains.reduce((a, b) => a + b, 0) / gains.length : null;
}

/** One row per model with RMSE and R² per horizon, averaged across floors, plus the best RMSE per horizon. */
export function comparison(benchmark) {
  const rows = MODEL_ORDER.map((model) => {
    const row = { model };
    for (const h of HORIZONS) {
      const scores = benchmark.filter((b) => b.model === model && b.horizon === h);
      row[`${h}_rmse`] = average(scores, "rmse");
      row[`${h}_r2`] = average(scores, "r2");
    }
    return row;
  }).filter((row) => HORIZONS.some((h) => row[`${h}_rmse`] != null));

  const bestRmse = {};
  for (const h of HORIZONS) {
    const values = rows.map((r) => r[`${h}_rmse`]).filter((v) => v != null);
    bestRmse[h] = values.length ? Math.min(...values) : null;
  }
  return { rows, bestRmse };
}

export function detectionSummary(evals) {
  if (!evals.length) return { recall: null, precision: null, bestFloor: null };
  return {
    recall: average(evals, "recall"),
    precision: average(evals, "precision"),
    bestFloor: [...evals].sort((a, b) => b.f1 - a.f1)[0],
  };
}
