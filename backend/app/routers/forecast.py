from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.config import FLOORS, HORIZONS
from app.services import forecasts, training
from app.services.readings import readings_df

router = APIRouter(prefix="/forecast", tags=["forecast"])

Floor = Annotated[int, Query(ge=min(FLOORS), le=max(FLOORS))]
LIVE_COLUMNS = ("total_kwh", "hvac_kwh", "lighting_kwh", "plug_kwh", "elevator_kwh", "outdoor_temp_c", "occupancy")


def _check_horizon(horizon: str) -> None:
    if horizon not in HORIZONS:
        raise HTTPException(400, f"horizon must be one of {list(HORIZONS)}")


@router.get("")
def forecast(floor: Floor, horizon: str = Query("24h")):
    _check_horizon(horizon)
    result = forecasts.get_forecast(floor, horizon)
    if result is None:
        raise HTTPException(404, "No trained model yet for this floor/horizon - try /retrain first")
    return result


@router.get("/history")
def forecast_history(floor: Floor, horizon: str = Query("24h"), limit: int = 100):
    _check_horizon(horizon)
    return forecasts.get_forecast_history(floor, horizon, limit)


@router.get("/live")
def live_series(floor: Floor, hours: int = 72):
    df = readings_df(floor)
    if df.empty:
        raise HTTPException(404, "No readings for this floor yet")
    df = df.sort_values("ts").tail(hours)
    return [{"ts": row.ts.isoformat(), **{col: getattr(row, col) for col in LIVE_COLUMNS}} for row in df.itertuples()]


@router.get("/models")
def model_runs():
    return training.latest_model_runs()


@router.get("/benchmark")
def model_benchmark():
    return training.model_benchmark()
