import { useEffect, useState } from "react";
import Topbar from "../components/Topbar";
import KpiCard from "../components/KpiCard";
import { TopProgress } from "../components/Skeleton";
import { useToast } from "../context/ToastContext";
import { getAnomalyEvaluation, getBenchmark, getModelRuns } from "../api";
import { signed } from "../format";
import { AnomalyEvalTable, BasePaperTable, ComparisonTable, RunsChart, RunsTable } from "./models/Sections";
import { averageImprovement, chartRows, comparison, detectionSummary, hourlyAverages } from "./models/stats";

export default function Models() {
  const { showToast } = useToast();
  const [runs, setRuns] = useState([]);
  const [evals, setEvals] = useState([]);
  const [benchmark, setBenchmark] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    Promise.all([getModelRuns(), getAnomalyEvaluation(), getBenchmark()])
      .then(([runData, evalData, benchData]) => {
        setRuns(runData);
        setEvals(evalData);
        setBenchmark(benchData);
      })
      .catch(() => showToast("Couldn't load model lab data — check the API.", "error"))
      .finally(() => setLoading(false));
  }, [showToast]);

  const improvement = averageImprovement(runs);
  const detection = detectionSummary(evals);
  const compared = comparison(benchmark);

  return (
    <div>
      <Topbar
        title="Model Lab"
        subtitle="Every training run - GRU + XGBoost ensemble vs. the naive persistence baseline it must beat."
      />

      <TopProgress active={loading} />

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 16, marginBottom: 20 }}>
        <KpiCard
          label="Forecast accuracy vs. a simple guess"
          loading={loading && improvement == null}
          value={improvement != null ? signed(improvement, 0) : "—"}
          unit="%"
          accent="var(--teal)"
          hint="Averaged across every floor and horizon trained so far"
        />
        <KpiCard
          label="Unusual spikes caught"
          loading={loading && detection.recall == null}
          value={detection.recall != null ? (detection.recall * 100).toFixed(0) : "—"}
          unit="% of test spikes"
          accent="var(--coral)"
          hint={
            detection.precision != null
              ? `${(detection.precision * 100).toFixed(0)}% of flagged spikes were real, not false alarms`
              : "Tested with known planted spikes"
          }
        />
      </div>

      <button className="btn btn-ghost" onClick={() => setShowAdvanced((shown) => !shown)} style={{ marginBottom: 20 }}>
        {showAdvanced ? "Hide technical details" : "Show technical details"}
      </button>

      {!showAdvanced && detection.bestFloor && (
        <div className="card" style={{ color: "var(--ink-soft)", fontSize: 13.5 }}>
          Floor {detection.bestFloor.floor} has the most reliable anomaly detection right now, catching{" "}
          {(detection.bestFloor.recall * 100).toFixed(0)}% of planted test spikes. Click "Show technical details" above
          for the full accuracy breakdown, per-floor numbers, and how GridSentry compares to the published research it's
          based on.
        </div>
      )}

      {showAdvanced && (
        <>
          <RunsChart rows={chartRows(runs)} />
          <RunsTable runs={runs} />
          <ComparisonTable rows={compared.rows} bestRmse={compared.bestRmse} loading={loading} />
          <BasePaperTable ours={hourlyAverages(runs)} />
          <AnomalyEvalTable evals={evals} loading={loading} />
        </>
      )}
    </div>
  );
}
