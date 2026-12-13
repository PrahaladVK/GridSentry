import { useCallback, useEffect, useState } from "react";
import Topbar from "../components/Topbar";
import KpiCard from "../components/KpiCard";
import { TopProgress } from "../components/Skeleton";
import { useToast } from "../context/ToastContext";
import {
  generateReport,
  getAlertSettings,
  getAlerts,
  getSavedReports,
  getWeeklyReport,
  reportDownloadUrl,
  sendTestAlert,
} from "../api";
import DataTable, { EmptyRow, Row, Td, Th } from "../components/DataTable";
import { BAD, GOOD, fixed, signed } from "../format";

const STATUS_COLOR = { sent: GOOD, logged: GOOD, failed: BAD, suppressed: "#a06a00" };
const FLOOR_HEAD = ["Floor", "Week kWh", "Change", "Avg kWh/h", "Peak kWh", "Anomalies (high)", "Open", "Forecast MAE"];
const ALERT_HEAD = ["When", "Floor", "Channel", "Status", "Message"];

function alertSummary(settings, channels) {
  const sending = settings
    ? `${channels.length ? `Sending by ${channels.join(" and ")}` : "No email or SMS configured, so alerts are only logged"}. `
    : "";
  return (
    `${sending}Limits: one alert per floor every ${settings?.cooldown_minutes ?? 60} minutes, ` +
    `at most ${settings?.max_per_hour ?? 6} per hour.`
  );
}

export default function Reports() {
  const { showToast } = useToast();
  const [report, setReport] = useState(null);
  const [saved, setSaved] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [alertSettings, setAlertSettings] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    return Promise.all([getWeeklyReport(), getSavedReports(), getAlerts(), getAlertSettings()])
      .then(([r, s, a, cfg]) => {
        setReport(r);
        setSaved(s);
        setAlerts(a);
        setAlertSettings(cfg);
      })
      .catch(() => showToast("Couldn't load the report - check the API.", "error"));
  }, [showToast]);

  useEffect(() => {
    load().finally(() => setLoading(false));
  }, [load]);

  const onSave = async () => {
    setBusy(true);
    try {
      const out = await generateReport();
      showToast(`Saved ${out.pdf} and ${out.csv}`, "success");
      setSaved(await getSavedReports());
    } catch {
      showToast("Couldn't save the report.", "error");
    } finally {
      setBusy(false);
    }
  };

  const onTestAlert = async () => {
    setBusy(true);
    try {
      const out = await sendTestAlert();
      showToast(`Test alert: ${out.map((o) => `${o.channel} ${o.status}`).join(", ")}`, "success");
      setAlerts(await getAlerts());
    } catch {
      showToast("Couldn't send the test alert.", "error");
    } finally {
      setBusy(false);
    }
  };

  const total = report?.total;
  const channels = alertSettings
    ? [alertSettings.email_enabled && "email", alertSettings.sms_enabled && "SMS"].filter(Boolean)
    : [];

  return (
    <div>
      <Topbar
        title="Reports & Alerts"
        subtitle="A weekly consumption summary for facility managers, and the alerts sent on high-severity anomalies."
      />

      <TopProgress active={loading} />

      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16, marginBottom: 20 }}>
        <KpiCard
          label="Energy used this week"
          loading={loading}
          value={total ? total.week_kwh.toFixed(0) : "—"}
          unit="kWh"
          accent="var(--sun)"
          hint={report ? `${report.period_start.slice(0, 10)} to ${report.period_end.slice(0, 10)}` : ""}
        />
        <KpiCard
          label="Change vs. last week"
          loading={loading}
          value={signed(total?.change_pct)}
          unit="%"
          accent="var(--teal)"
          hint={total ? `Previous week: ${total.previous_week_kwh.toFixed(0)} kWh` : ""}
        />
        <KpiCard
          label="Anomalies this week"
          loading={loading}
          value={total ? String(total.anomalies) : "—"}
          unit=""
          accent="var(--coral)"
          hint={total ? `${total.high_anomalies} high severity` : ""}
        />
      </div>

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 20 }}>
        <a className="btn btn-primary" href={reportDownloadUrl("pdf")} style={{ textDecoration: "none" }}>
          Download PDF
        </a>
        <a className="btn btn-ghost" href={reportDownloadUrl("csv")} style={{ textDecoration: "none" }}>
          Download CSV
        </a>
        <button className="btn btn-ghost" onClick={onSave} disabled={busy}>
          Save this week's report
        </button>
      </div>

      <DataTable
        title="Weekly summary by floor"
        description="Forecast accuracy is checked against the readings that arrived after each forecast was served. A report is also saved automatically every Monday at 06:00."
        head={FLOOR_HEAD.map((h) => (
          <Th key={h}>{h}</Th>
        ))}
      >
        {(report?.floors || []).map((f) => (
          <Row key={f.floor}>
            <Td style={{ fontWeight: 600 }}>Floor {f.floor}</Td>
            <Td>{fixed(f.week_kwh, 1)}</Td>
            <Td style={{ color: f.change_pct > 0 ? BAD : GOOD, fontWeight: 700 }}>{signed(f.change_pct, 1, "%")}</Td>
            <Td>{fixed(f.avg_kwh_per_hour, 3)}</Td>
            <Td>{fixed(f.peak_kwh, 3)}</Td>
            <Td>
              {f.high_anomalies + f.medium_anomalies} ({f.high_anomalies})
            </Td>
            <Td>{f.open_anomalies}</Td>
            <Td>{fixed(f.forecast_mae, 3)}</Td>
          </Row>
        ))}
        {!report && !loading && (
          <EmptyRow colSpan={FLOOR_HEAD.length}>No readings yet - nothing to report on.</EmptyRow>
        )}
      </DataTable>

      <DataTable
        title="Alert log"
        description={alertSummary(alertSettings, channels)}
        actions={
          <button className="btn btn-ghost" onClick={onTestAlert} disabled={busy}>
            Send test alert
          </button>
        }
        head={ALERT_HEAD.map((h) => (
          <Th key={h}>{h}</Th>
        ))}
      >
        {alerts.map((a) => (
          <Row key={a.id}>
            <Td style={{ color: "var(--ink-faint)" }}>
              {/* The API sends UTC without a zone marker. */}
              {new Date(`${a.created_at}Z`).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
            </Td>
            <Td>{a.floor || "—"}</Td>
            <Td>{a.channel}</Td>
            <Td style={{ fontWeight: 700, color: STATUS_COLOR[a.status] || "inherit" }}>
              {a.status}
              {a.detail ? <span style={{ fontWeight: 400, color: "var(--ink-faint)" }}> ({a.detail})</span> : null}
            </Td>
            <Td>{a.subject}</Td>
          </Row>
        ))}
        {alerts.length === 0 && !loading && (
          <EmptyRow colSpan={ALERT_HEAD.length}>
            No alerts yet. One is raised when a new high-severity anomaly is detected.
          </EmptyRow>
        )}
      </DataTable>

      {saved.length > 0 && (
        <div className="card" style={{ color: "var(--ink-soft)", fontSize: 13 }}>
          <strong style={{ color: "var(--ink)" }}>Saved on the server:</strong>{" "}
          {saved
            .slice(0, 6)
            .map((s) => s.name)
            .join(", ")}
        </div>
      )}
    </div>
  );
}
