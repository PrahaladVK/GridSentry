"""Nightly training: the ensemble for every floor and horizon, the comparison models, and
the anomaly detector's score on injected faults."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.anomaly.evaluation import evaluate_detection
from app.config import FLOORS, HORIZONS
from app.db import AnomalyEval, BaselineRun, ModelRun, session_scope
from app.metrics import METRIC_KEYS, metric_values
from app.models import baselines, ensemble
from app.services import forecasts, model_store
from app.services.readings import readings_df

# About 12 days of hourly data: enough for the 7-day lag features plus a validation window.
MIN_TRAINING_ROWS = 300
RECENT_RUNS = 20


def _stored_metrics(row: ModelRun | BaselineRun) -> dict:
    return {k: getattr(row, k) for k in METRIC_KEYS}


def _record_model_run(session: Session, building_id: str, floor: int, horizon: str, bundle: dict) -> None:
    session.add(
        ModelRun(
            building_id=building_id,
            floor=floor,
            horizon=horizon,
            version=datetime.utcnow().strftime("v%Y%m%d%H%M%S"),
            **metric_values(bundle["blended_metrics"]),
            baseline_rmse=bundle["baseline_metrics"].get("rmse"),
            active=True,
        )
    )


def _record_benchmark(
    session: Session, building_id: str, floor: int, horizon: str, df: pd.DataFrame, bundle: dict
) -> None:
    """Score the comparison models on the same validation window as the ensemble."""
    scores = baselines.benchmark(df, HORIZONS[horizon])
    scores["xgboost"] = bundle["xgb"]["metrics"]
    scores["gru"] = bundle["gru"]["metrics"]
    scores["ensemble"] = bundle["blended_metrics"]
    for model_name, metrics in scores.items():
        session.add(
            BaselineRun(
                building_id=building_id, floor=floor, horizon=horizon, model=model_name, **metric_values(metrics)
            )
        )


def _record_anomaly_eval(session: Session, building_id: str, floor: int, df: pd.DataFrame) -> None:
    session.add(AnomalyEval(building_id=building_id, floor=floor, **evaluate_detection(df)))


def train_all_models(building_id: str) -> list[dict]:
    """Retrain everything. Returns the ensemble's validation metrics per floor and horizon."""
    summaries = []
    with session_scope() as session:
        for floor in FLOORS:
            df = readings_df(floor)
            if len(df) < MIN_TRAINING_ROWS:
                continue
            for horizon, steps in HORIZONS.items():
                bundle = ensemble.train_ensemble(df, steps)
                model_store.save(floor, horizon, bundle)
                _record_model_run(session, building_id, floor, horizon, bundle)
                _record_benchmark(session, building_id, floor, horizon, df, bundle)
                summaries.append({"floor": floor, "horizon": horizon, **bundle["blended_metrics"]})
            _record_anomaly_eval(session, building_id, floor, df)
        session.commit()
    forecasts.clear_cache()
    return summaries


def latest_model_runs() -> list[dict]:
    with session_scope() as session:
        rows = session.execute(select(ModelRun).order_by(ModelRun.trained_at.desc()).limit(RECENT_RUNS)).scalars().all()
    return [
        {
            "version": r.version,
            "floor": r.floor,
            "horizon": r.horizon,
            "trained_at": r.trained_at.isoformat(),
            **_stored_metrics(r),
            "baseline_rmse": r.baseline_rmse,
        }
        for r in rows
    ]


def model_benchmark() -> list[dict]:
    """The newest score for each floor, horizon and model."""
    with session_scope() as session:
        rows = (
            session.execute(select(BaselineRun).order_by(BaselineRun.trained_at.desc(), BaselineRun.id.desc()))
            .scalars()
            .all()
        )
    newest: dict[tuple[int, str, str], BaselineRun] = {}
    for r in rows:
        newest.setdefault((r.floor, r.horizon, r.model), r)

    horizon_order = list(HORIZONS)
    ordered = sorted(newest.values(), key=lambda r: (r.floor, horizon_order.index(r.horizon), r.model))
    return [
        {
            "floor": r.floor,
            "horizon": r.horizon,
            "model": r.model,
            "trained_at": r.trained_at.isoformat(),
            **_stored_metrics(r),
        }
        for r in ordered
    ]
