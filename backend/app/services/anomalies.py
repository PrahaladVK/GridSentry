"""Anomaly scans over the readings, and the anomalies users acknowledge or resolve."""

from __future__ import annotations

import logging

import pandas as pd
from sqlalchemy import select

from app.anomaly.detector import detect
from app.config import FLOORS
from app.db import Anomaly, AnomalyEval, session_scope
from app.services import alerts
from app.services.readings import readings_df

log = logging.getLogger(__name__)

STATUSES = ("open", "acknowledged", "resolved")
# The control chart needs about a week of history before its limits mean anything.
MIN_SCAN_ROWS = 200
# Only the newest flags are stored; older ones were stored by earlier scans.
NEWEST_FLAGS = 30


def _anomaly_from_row(building_id: str, floor: int, row: pd.Series) -> Anomaly:
    expected = row["expected"] if pd.notna(row["expected"]) else row["total_kwh"]
    return Anomaly(
        building_id=building_id,
        floor=floor,
        ts=row["ts"],
        metric="total_kwh",
        value=float(row["total_kwh"]),
        expected=float(expected),
        score=float(row["autoencoder_score"]),
        method=row["method"],
        severity=row["severity"],
    )


def run_anomaly_scan(building_id: str) -> int:
    """Store newly flagged readings and send alerts for them. Returns how many were new."""
    new_count = 0
    with session_scope() as session:
        for floor in FLOORS:
            df = readings_df(floor)
            if len(df) < MIN_SCAN_ROWS:
                continue
            flagged = detect(df)
            newest = flagged[flagged["is_anomaly"]].tail(NEWEST_FLAGS)
            already_stored = set(
                session.execute(
                    select(Anomaly.ts).where(Anomaly.floor == floor, Anomaly.building_id == building_id)
                ).scalars()
            )
            for _, row in newest.iterrows():
                if row["ts"] not in already_stored:
                    session.add(_anomaly_from_row(building_id, floor, row))
                    new_count += 1
        session.commit()

    if new_count:
        try:
            alerts.dispatch_pending()
        except Exception as exc:  # a broken mail server must not stop the scan
            log.warning("alert dispatch failed: %s", exc)
    return new_count


def get_anomalies(floor: int | None = None, status: str | None = None, limit: int = 100) -> list[dict]:
    stmt = select(Anomaly).order_by(Anomaly.ts.desc()).limit(limit)
    if floor is not None:
        stmt = stmt.where(Anomaly.floor == floor)
    if status is not None:
        stmt = stmt.where(Anomaly.status == status)
    with session_scope() as session:
        rows = session.execute(stmt).scalars().all()
    return [
        {
            "id": r.id,
            "floor": r.floor,
            "ts": r.ts.isoformat(),
            "metric": r.metric,
            "value": r.value,
            "expected": r.expected,
            "score": r.score,
            "method": r.method,
            "severity": r.severity,
            "status": r.status,
        }
        for r in rows
    ]


def update_anomaly_status(anomaly_id: int, status: str) -> bool:
    """Returns False if there is no such anomaly."""
    with session_scope() as session:
        row = session.get(Anomaly, anomaly_id)
        if row is None:
            return False
        row.status = status
        session.commit()
        return True


def latest_anomaly_evals() -> list[dict]:
    """How well the detector caught injected faults, from the latest training run per floor."""
    with session_scope() as session:
        rows = (
            session.execute(select(AnomalyEval).order_by(AnomalyEval.evaluated_at.desc()).limit(len(FLOORS)))
            .scalars()
            .all()
        )
    return [
        {
            "floor": r.floor,
            "evaluated_at": r.evaluated_at.isoformat(),
            "n_injected": r.n_injected,
            "true_positives": r.true_positives,
            "false_positives": r.false_positives,
            "false_negatives": r.false_negatives,
            "precision": r.precision,
            "recall": r.recall,
            "f1": r.f1,
        }
        for r in rows
    ]
