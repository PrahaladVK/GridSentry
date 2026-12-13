import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DataTable, { EmptyRow, Row, Td, Th } from "../../components/DataTable";
import { BAD, GOOD, fixed, improvementPct } from "../../format";
import { HORIZONS, MODEL_LABELS } from "./stats";

// Published results for the base paper's three occupancy-aware LSTM models.
const BASE_PAPER_MODELS = [
  {
    key: "A",
    label: "Model A (Temp + Occupancy)",
    rmse: 0.25374,
    mse: 0.06438,
    mae: 0.09306,
    mape: 0.04135,
    r2: 0.98901,
    adj_r2: 0.98899,
  },
  {
    key: "B",
    label: "Model B (Occupancy only)",
    rmse: 0.36216,
    mse: 0.13116,
    mae: 0.21339,
    mape: 0.10975,
    r2: 0.97762,
    adj_r2: 0.97757,
  },
  {
    key: "C",
    label: "Model C (Temperature only)",
    rmse: 0.29156,
    mse: 0.08501,
    mae: 0.15018,
    mape: 0.07802,
    r2: 0.98549,
    adj_r2: 0.98546,
  },
];

const METRIC_ROWS = [
  { key: "rmse", label: "RMSE", digits: 4 },
  { key: "mse", label: "MSE", digits: 4 },
  { key: "mae", label: "MAE", digits: 4 },
  { key: "mape", label: "MAPE", digits: 3, suffix: "%" },
  { key: "r2", label: "R²", digits: 4 },
  { key: "adj_r2", label: "Adjusted R²", digits: 4 },
];

const axisTick = { fill: "#9a91ab" };

export function RunsChart({ rows }) {
  return (
    <div className="card" style={{ marginBottom: 20 }}>
      <h3 style={{ fontSize: 16, marginBottom: 14 }}>RMSE over recent training runs</h3>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={rows}>
          <CartesianGrid stroke="#ffe9cc" strokeDasharray="4 6" vertical={false} />
          <XAxis dataKey="version" tick={{ ...axisTick, fontSize: 10.5 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ ...axisTick, fontSize: 11 }} axisLine={false} tickLine={false} width={36} />
          <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #ffe4bf", fontSize: 12.5 }} />
          <Legend wrapperStyle={{ fontSize: 12.5 }} />
          <Bar dataKey="Ensemble RMSE" fill="#ffb703" radius={[6, 6, 0, 0]} />
          <Bar dataKey="Baseline RMSE" fill="#8338ec" radius={[6, 6, 0, 0]} opacity={0.55} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function Improvement({ pct }) {
  if (pct == null) return null;
  return (
    <span style={{ color: pct >= 0 ? GOOD : BAD, fontWeight: 700 }}>
      {pct >= 0 ? "▲" : "▼"} {Math.abs(pct).toFixed(1)}%
    </span>
  );
}

export function RunsTable({ runs }) {
  const head = ["Version", "Floor", "Horizon", "Trained at", "RMSE", "MAE", "MAPE", "Baseline RMSE", "Improvement"];
  return (
    <DataTable
      head={head.map((h) => (
        <Th key={h}>{h}</Th>
      ))}
    >
      {runs.map((r) => (
        <Row key={r.version}>
          <Td style={{ fontWeight: 600 }}>{r.version}</Td>
          <Td>{r.floor ?? "—"}</Td>
          <Td>{r.horizon ?? "—"}</Td>
          <Td style={{ color: "var(--ink-faint)" }}>
            {new Date(r.trained_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
          </Td>
          <Td>{r.rmse?.toFixed(3)}</Td>
          <Td>{r.mae?.toFixed(3)}</Td>
          <Td>{r.mape?.toFixed(2)}%</Td>
          <Td style={{ color: "var(--ink-faint)" }}>{r.baseline_rmse?.toFixed(3)}</Td>
          <Td>
            <Improvement pct={improvementPct(r.rmse, r.baseline_rmse)} />
          </Td>
        </Row>
      ))}
    </DataTable>
  );
}

export function ComparisonTable({ rows, bestRmse, loading }) {
  const head = [
    <Th key="model">Model</Th>,
    ...HORIZONS.flatMap((h) => [<Th key={`${h}-rmse`}>{h} RMSE</Th>, <Th key={`${h}-r2`}>{h} R²</Th>]),
  ];
  return (
    <DataTable
      title="Model comparison"
      description="Every model is scored on the same held-out validation window, averaged across the four floors. Lower RMSE is better; the best value in each horizon is highlighted."
      head={head}
    >
      {rows.map((row) => (
        <Row key={row.model}>
          <Td style={{ fontWeight: 600 }}>{MODEL_LABELS[row.model]}</Td>
          {HORIZONS.flatMap((h) => {
            const rmse = row[`${h}_rmse`];
            const best = rmse != null && rmse === bestRmse[h];
            return [
              <Td key={`${h}-rmse`} style={{ fontWeight: best ? 800 : 400, color: best ? GOOD : "inherit" }}>
                {fixed(rmse, 4)}
              </Td>,
              <Td key={`${h}-r2`} style={{ color: "var(--ink-soft)" }}>
                {fixed(row[`${h}_r2`], 3)}
              </Td>,
            ];
          })}
        </Row>
      ))}
      {rows.length === 0 && !loading && (
        <EmptyRow colSpan={1 + HORIZONS.length * 2}>
          No comparison yet - trigger a retrain to benchmark the models.
        </EmptyRow>
      )}
    </DataTable>
  );
}

export function BasePaperTable({ ours }) {
  const head = [
    <Th key="metric">Metric</Th>,
    ...BASE_PAPER_MODELS.map((m) => (
      <Th key={m.key} style={{ textTransform: "none" }}>
        {m.label}
      </Th>
    )),
    <Th key="ours" style={{ color: "var(--sun)", fontWeight: 800, textTransform: "none" }}>
      GridSentry
    </Th>,
  ];
  return (
    <DataTable
      title="Forecasting vs. base paper (Anan et al., 2024)"
      description="Same metric set the base paper reports for its occupancy-aware LSTM models. GridSentry's column is the live GRU + XGBoost ensemble, 1-hour horizon, averaged across all four floors."
      head={head}
    >
      {METRIC_ROWS.map((row) => (
        <Row key={row.key}>
          <Td style={{ fontWeight: 700, color: "var(--ink-soft)" }}>{row.label}</Td>
          {BASE_PAPER_MODELS.map((m) => (
            <Td key={m.key}>{fixed(m[row.key], row.digits, row.suffix)}</Td>
          ))}
          <Td style={{ fontWeight: 700 }}>{fixed(ours[row.key], row.digits, row.suffix)}</Td>
        </Row>
      ))}
    </DataTable>
  );
}

const pct = (share) => `${(share * 100).toFixed(1)}%`;

export function AnomalyEvalTable({ evals, loading }) {
  const head = [
    "Floor",
    "Injected",
    "True Positives",
    "False Positives",
    "False Negatives",
    "Precision",
    "Recall",
    "F1",
  ];
  return (
    <DataTable
      title="Anomaly detection evaluation"
      description="Precision, recall, and F1 aren't meaningful for the forecasting task above (it's regression, not classification) - but they are for anomaly detection. Computed each retrain by injecting known synthetic spikes (3.5x the reading, at random timestamps) into a copy of each floor's real data, then checking whether the control-chart + autoencoder detector catches them."
      head={head.map((h) => (
        <Th key={h}>{h}</Th>
      ))}
      style={{ marginBottom: 0 }}
    >
      {evals.map((e) => (
        <Row key={e.floor}>
          <Td style={{ fontWeight: 600 }}>Floor {e.floor}</Td>
          <Td>{e.n_injected}</Td>
          <Td style={{ color: GOOD }}>{e.true_positives}</Td>
          <Td style={{ color: BAD }}>{e.false_positives}</Td>
          <Td style={{ color: BAD }}>{e.false_negatives}</Td>
          <Td style={{ fontWeight: 700 }}>{pct(e.precision)}</Td>
          <Td style={{ fontWeight: 700 }}>{pct(e.recall)}</Td>
          <Td style={{ fontWeight: 700 }}>{pct(e.f1)}</Td>
        </Row>
      ))}
      {evals.length === 0 && !loading && (
        <EmptyRow colSpan={head.length}>No evaluation yet - trigger a retrain to run it.</EmptyRow>
      )}
    </DataTable>
  );
}
