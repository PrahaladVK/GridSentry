"""Forecasts from the trained ensembles, and how they compared with what happened."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import select

from app.config import BUILDING_ID, HORIZONS
from app.db import Forecast, session_scope
from app.models import ensemble
from app.models.explain import top_features
from app.services import model_store
from app.services.readings import readings_df

# The dashboard polls several endpoints that each want the same forecast.
CACHE_TTL = timedelta(seconds=20)
_cache: dict[tuple[int, str], tuple[datetime, dict]] = {}


def clear_cache() -> None:
    """Call when readings or models change."""
    _cache.clear()


def _save_forecast(floor: int, horizon: str, target_ts: pd.Timestamp, result: dict, features: list) -> None:
    with session_scope() as session:
        session.add(
            Forecast(
                building_id=BUILDING_ID,
                floor=floor,
                horizon=horizon,
                target_ts=target_ts,
                predicted=result["predicted"],
                lower=result["lower"],
                upper=result["upper"],
                baseline_persistence=result["naive_persistence"],
                top_features=json.dumps(features),
            )
        )
        session.commit()


def get_forecast(floor: int, horizon: str) -> dict | None:
    """A new forecast from the latest readings. Each one is stored so it can be scored later."""
    cached = _cache.get((floor, horizon))
    if cached and datetime.utcnow() - cached[0] < CACHE_TTL:
        return cached[1]

    bundle = model_store.load(floor, horizon)
    df = readings_df(floor)
    if bundle is None or df.empty:
        return None

    result = ensemble.predict(bundle, df)
    features = top_features(bundle["xgb"], df)
    target_ts = df["ts"].max() + pd.Timedelta(hours=HORIZONS[horizon])
    _save_forecast(floor, horizon, target_ts, result, features)

    payload = {
        "floor": floor,
        "horizon": horizon,
        "generated_at": datetime.utcnow().isoformat(),
        "target_ts": target_ts.isoformat(),
        **result,
        "top_features": features,
        "model_metrics": bundle["blended_metrics"],
        "baseline_metrics": bundle["baseline_metrics"],
    }
    _cache[(floor, horizon)] = (datetime.utcnow(), payload)
    return payload


def backfill_actuals(floor: int) -> int:
    """Fill in the real reading for past forecasts whose target time has arrived."""
    df = readings_df(floor)
    if df.empty:
        return 0
    actual_by_ts = df.set_index("ts")["total_kwh"].to_dict()

    updated = 0
    with session_scope() as session:
        pending = (
            session.execute(select(Forecast).where(Forecast.floor == floor, Forecast.actual.is_(None))).scalars().all()
        )
        for row in pending:
            actual = actual_by_ts.get(row.target_ts)
            if actual is not None:
                row.actual = float(actual)
                updated += 1
        if updated:
            session.commit()
    return updated


def get_forecast_history(floor: int, horizon: str, limit: int = 100) -> list[dict]:
    """Past forecasts, oldest first, with the actual value where it is known."""
    backfill_actuals(floor)
    with session_scope() as session:
        rows = (
            session.execute(
                select(Forecast)
                .where(Forecast.floor == floor, Forecast.horizon == horizon)
                .order_by(Forecast.generated_at.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
    return [
        {
            "generated_at": r.generated_at.isoformat(),
            "target_ts": r.target_ts.isoformat(),
            "predicted": r.predicted,
            "lower": r.lower,
            "upper": r.upper,
            "actual": r.actual,
            "baseline_persistence": r.baseline_persistence,
        }
        for r in reversed(rows)
    ]
