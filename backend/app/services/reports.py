"""The weekly report: consumption, anomalies and forecast accuracy, as JSON, CSV or PDF."""

from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timedelta

import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from app.config import BUILDING_ID, BUILDING_NAME, FLOORS, HORIZONS, REPORT_DIR
from app.db import Anomaly, Forecast, ModelRun, session_scope
from app.services.readings import readings_df

log = logging.getLogger(__name__)

PERIOD = timedelta(days=7)

CSV_COLUMNS = [
    "floor",
    "week_kwh",
    "previous_week_kwh",
    "change_pct",
    "avg_kwh_per_hour",
    "peak_kwh",
    "peak_time",
    "high_anomalies",
    "medium_anomalies",
    "open_anomalies",
    "forecasts_checked",
    "forecast_mae",
    "forecast_mape_pct",
]


def _pct_change(now: float, before: float) -> float | None:
    return round((now - before) / before * 100, 2) if before else None


def _round(value: float | None, digits: int) -> float | None:
    return round(value, digits) if value is not None else None


def report_stem(report: dict) -> str:
    """File name without extension, e.g. gridsentry_weekly_20160527."""
    return f"gridsentry_weekly_{report['period_end'][:10].replace('-', '')}"


def _period_records(start, end, floors) -> tuple[list[Anomaly], dict[int, int], list[Forecast], list[ModelRun]]:
    """Anomalies and scored forecasts in the period, open anomalies per floor, and every model run."""
    with session_scope() as session:
        anomalies = (
            session.execute(
                select(Anomaly).where(Anomaly.building_id == BUILDING_ID, Anomaly.ts >= start, Anomaly.ts <= end)
            )
            .scalars()
            .all()
        )
        open_counts = {
            f: len(session.execute(select(Anomaly.id).where(Anomaly.floor == f, Anomaly.status == "open")).all())
            for f in floors
        }
        scored = (
            session.execute(
                select(Forecast).where(
                    Forecast.building_id == BUILDING_ID,
                    Forecast.actual.is_not(None),
                    Forecast.target_ts >= start,
                    Forecast.target_ts <= end,
                )
            )
            .scalars()
            .all()
        )
        runs = session.execute(select(ModelRun).order_by(ModelRun.trained_at.desc())).scalars().all()
    return anomalies, open_counts, scored, runs


def _floor_summary(floor, week, before, anomalies, scored, open_count) -> dict:
    week_kwh = float(week["total_kwh"].sum())
    prev_kwh = float(before["total_kwh"].sum())
    peak = week.loc[week["total_kwh"].idxmax()] if len(week) else None
    errors = [abs(r.predicted - r.actual) for r in scored]
    pct_errors = [abs(r.predicted - r.actual) / r.actual * 100 for r in scored if r.actual]
    return {
        "floor": floor,
        "week_kwh": round(week_kwh, 2),
        "previous_week_kwh": round(prev_kwh, 2),
        "change_pct": _pct_change(week_kwh, prev_kwh),
        "avg_kwh_per_hour": round(week_kwh / len(week), 3) if len(week) else None,
        "peak_kwh": round(float(peak["total_kwh"]), 3) if peak is not None else None,
        "peak_time": peak["ts"].strftime("%Y-%m-%d %H:%M") if peak is not None else None,
        "high_anomalies": sum(1 for a in anomalies if a.severity == "high"),
        "medium_anomalies": sum(1 for a in anomalies if a.severity == "medium"),
        "open_anomalies": open_count,
        "forecasts_checked": len(scored),
        "forecast_mae": round(sum(errors) / len(errors), 4) if errors else None,
        "forecast_mape_pct": round(sum(pct_errors) / len(pct_errors), 2) if pct_errors else None,
    }


def _current_models(runs: list[ModelRun]) -> list[dict]:
    """The newest run for each floor and horizon."""
    models = []
    seen = set()
    for r in runs:
        key = (r.floor, r.horizon)
        if key in seen or r.horizon not in HORIZONS:
            continue
        seen.add(key)
        models.append(
            {
                "floor": r.floor,
                "horizon": r.horizon,
                "rmse": _round(r.rmse, 4),
                "r2": _round(r.r2, 4),
                "baseline_rmse": _round(r.baseline_rmse, 4),
                "version": r.version,
            }
        )
    horizon_order = list(HORIZONS)
    models.sort(key=lambda m: (m["floor"] or 0, horizon_order.index(m["horizon"])))
    return models


def build_weekly_report() -> dict | None:
    """Summarise the seven days ending at the newest reading, against the seven before."""
    frames = {floor: readings_df(floor) for floor in FLOORS}
    frames = {f: df for f, df in frames.items() if not df.empty}
    if not frames:
        return None

    end = max(df["ts"].max() for df in frames.values())
    start = end - PERIOD + pd.Timedelta(hours=1)
    prev_start = start - PERIOD
    anomalies, open_counts, scored, runs = _period_records(start, end, frames)

    floors = []
    daily: dict[str, float] = {}
    for floor, df in sorted(frames.items()):
        week = df[(df["ts"] >= start) & (df["ts"] <= end)]
        before = df[(df["ts"] >= prev_start) & (df["ts"] < start)]
        for day, kwh in week.groupby(week["ts"].dt.strftime("%Y-%m-%d"))["total_kwh"].sum().items():
            daily[day] = daily.get(day, 0.0) + float(kwh)
        floors.append(
            _floor_summary(
                floor,
                week,
                before,
                [a for a in anomalies if a.floor == floor],
                [r for r in scored if r.floor == floor],
                open_counts[floor],
            )
        )

    total_week = sum(f["week_kwh"] for f in floors)
    total_prev = sum(f["previous_week_kwh"] for f in floors)
    return {
        "building": BUILDING_NAME,
        "generated_at": datetime.utcnow().isoformat(timespec="seconds"),
        "period_start": start.strftime("%Y-%m-%d %H:%M"),
        "period_end": end.strftime("%Y-%m-%d %H:%M"),
        "total": {
            "week_kwh": round(total_week, 2),
            "previous_week_kwh": round(total_prev, 2),
            "change_pct": _pct_change(total_week, total_prev),
            "anomalies": len(anomalies),
            "high_anomalies": sum(1 for a in anomalies if a.severity == "high"),
        },
        "daily_kwh": [{"day": d, "kwh": round(v, 2)} for d, v in sorted(daily.items())],
        "floors": floors,
        "models": _current_models(runs),
    }


def to_csv(report: dict) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in report["floors"]:
        writer.writerow(row)
    total = report["total"]
    writer.writerow(
        {
            "floor": "all",
            "week_kwh": total["week_kwh"],
            "previous_week_kwh": total["previous_week_kwh"],
            "change_pct": total["change_pct"],
            "high_anomalies": total["high_anomalies"],
            "medium_anomalies": total["anomalies"] - total["high_anomalies"],
            "open_anomalies": sum(f["open_anomalies"] for f in report["floors"]),
        }
    )
    return out.getvalue()


def _fmt(value, digits: int = 2, suffix: str = "") -> str:
    return "-" if value is None else f"{value:.{digits}f}{suffix}"


HEADER_COLOUR = colors.HexColor("#2f3e46")
STRIPE_COLOUR = colors.HexColor("#f2f4f5")
GRID_COLOUR = colors.HexColor("#c9d1d4")
BAR_COLOUR = colors.HexColor("#e9893c")


def _styled_table(rows: list[list]) -> Table:
    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_COLOUR),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, STRIPE_COLOUR]),
                ("GRID", (0, 0), (-1, -1), 0.25, GRID_COLOUR),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _consumption_section(report: dict, styles) -> list:
    total = report["total"]
    summary = (
        f"The building used <b>{total['week_kwh']:.1f} kWh</b> this week "
        f"({_fmt(total['change_pct'], 1, '%')} against the previous week's {total['previous_week_kwh']:.1f} kWh). "
        f"{total['anomalies']} anomalies were flagged, {total['high_anomalies']} of them high severity."
    )
    rows = [["Floor", "Week kWh", "Prev kWh", "Change", "Avg kWh/h", "Peak kWh", "Peak time"]]
    for f in report["floors"]:
        rows.append(
            [
                f["floor"],
                _fmt(f["week_kwh"]),
                _fmt(f["previous_week_kwh"]),
                _fmt(f["change_pct"], 1, "%"),
                _fmt(f["avg_kwh_per_hour"], 3),
                _fmt(f["peak_kwh"], 3),
                f["peak_time"] or "-",
            ]
        )
    return [
        Paragraph("Consumption", styles["Heading2"]),
        Paragraph(summary, styles["Normal"]),
        Spacer(1, 4 * mm),
        _styled_table(rows),
        Spacer(1, 5 * mm),
    ]


def _daily_chart(report: dict, styles) -> list:
    if not report["daily_kwh"]:
        return []
    drawing = Drawing(170 * mm, 55 * mm)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 12 * mm, 10 * mm, 150 * mm, 40 * mm
    chart.data = [[d["kwh"] for d in report["daily_kwh"]]]
    chart.categoryAxis.categoryNames = [d["day"][5:] for d in report["daily_kwh"]]  # MM-DD
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.valueMin = 0
    chart.bars[0].fillColor = BAR_COLOUR
    drawing.add(chart)
    return [Paragraph("Daily building consumption (kWh)", styles["Heading3"]), drawing]


def _accuracy_section(report: dict, styles) -> list:
    rows = [["Floor", "High", "Medium", "Open", "Forecasts checked", "MAE (kWh)", "MAPE"]]
    for f in report["floors"]:
        rows.append(
            [
                f["floor"],
                f["high_anomalies"],
                f["medium_anomalies"],
                f["open_anomalies"],
                f["forecasts_checked"],
                _fmt(f["forecast_mae"], 3),
                _fmt(f["forecast_mape_pct"], 1, "%"),
            ]
        )
    return [Paragraph("Anomalies and forecast accuracy", styles["Heading2"]), _styled_table(rows), Spacer(1, 5 * mm)]


def _models_section(report: dict, styles) -> list:
    if not report["models"]:
        return []
    rows = [["Floor", "Horizon", "RMSE", "R2", "Persistence RMSE", "Version"]]
    for m in report["models"]:
        rows.append(
            [m["floor"], m["horizon"], _fmt(m["rmse"], 4), _fmt(m["r2"], 3), _fmt(m["baseline_rmse"], 4), m["version"]]
        )
    return [Paragraph("Current models", styles["Heading2"]), _styled_table(rows)]


def to_pdf(report: dict) -> bytes:
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="GridSentry weekly report",
        author="GridSentry",
    )
    story = [
        Paragraph("GridSentry weekly report", styles["Title"]),
        Paragraph(
            f"{report['building']} &nbsp;|&nbsp; {report['period_start']} to {report['period_end']}", styles["Normal"]
        ),
        Spacer(1, 6 * mm),
        *_consumption_section(report, styles),
        *_daily_chart(report, styles),
        *_accuracy_section(report, styles),
        *_models_section(report, styles),
        Spacer(1, 6 * mm),
        Paragraph(f"Generated {report['generated_at']} UTC by GridSentry.", styles["Italic"]),
    ]
    doc.build(story)
    return buf.getvalue()


def save_weekly_report() -> dict | None:
    """Write the current weekly report to the reports folder as CSV and PDF."""
    report = build_weekly_report()
    if report is None:
        return None
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stem = report_stem(report)
    csv_path, pdf_path = REPORT_DIR / f"{stem}.csv", REPORT_DIR / f"{stem}.pdf"
    csv_path.write_text(to_csv(report), encoding="utf-8")
    pdf_path.write_bytes(to_pdf(report))
    log.info("weekly report written to %s", REPORT_DIR)
    return {"csv": csv_path.name, "pdf": pdf_path.name, "period_end": report["period_end"]}


def list_saved_reports() -> list[dict]:
    if not REPORT_DIR.exists():
        return []
    files = sorted(REPORT_DIR.glob("gridsentry_weekly_*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "name": p.name,
            "size_kb": round(p.stat().st_size / 1024, 1),
            "created": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
        }
        for p in files
    ]
