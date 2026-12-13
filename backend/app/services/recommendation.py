"""Rule-based energy-saving tips for each floor, from its readings, forecasts and open anomalies."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

from app.config import FLOORS
from app.services import anomalies, forecasts
from app.services.readings import readings_df

# Thresholds for each tip. They are rules of thumb, not fitted values.
AFTERNOON_OFFSET = timedelta(hours=14)  # from the latest reading to tomorrow afternoon
WARM_QUANTILE = 0.85  # warmer than 85% of this floor's history
LOAD_SPIKE_RATIO = 1.25  # forecast this far above the last day's average
STANDBY_RATIO = 1.5  # plug load this far above its weekly median while the floor is empty
EMPTY_OCCUPANCY = 1
GROWTH_RATIO = 0.15  # 7-day forecast this far above persistence


def _climatology_temp(df: pd.DataFrame, target_ts: pd.Timestamp) -> float:
    by_hour = df.assign(hour=df["ts"].dt.hour).groupby("hour")["outdoor_temp_c"].mean()
    return float(by_hour.get(target_ts.hour, df["outdoor_temp_c"].mean()))


def build_recommendations(floor: int, df: pd.DataFrame, forecasts: dict, open_anomaly_count: int) -> list[dict]:
    tips = []
    df = df.sort_values("ts")
    latest = df.iloc[-1]

    forecast_24h = forecasts.get("24h")
    if forecast_24h:
        target_ts = latest["ts"] + AFTERNOON_OFFSET
        expected_temp = _climatology_temp(df, target_ts)
        recent_avg = df["total_kwh"].tail(24).mean()
        warm = expected_temp > df["outdoor_temp_c"].quantile(WARM_QUANTILE)
        if warm and forecast_24h["predicted"] > LOAD_SPIKE_RATIO * recent_avg:
            tips.append(
                {
                    "floor": floor,
                    "type": "weather_driven_load",
                    "priority": "high",
                    "message": (
                        f"Tomorrow afternoon typically runs warm on this floor (~{expected_temp:.1f}°C) and load is "
                        f"projected at {forecast_24h['predicted']:.2f} kWh, well above the recent "
                        f"{recent_avg:.2f} kWh average. Worth checking climate-control scheduling ahead of it."
                    ),
                }
            )

    baseline_plug = df["plug_kwh"].tail(24 * 7).median()
    empty = latest["occupancy"] <= EMPTY_OCCUPANCY
    if empty and baseline_plug > 0 and latest["plug_kwh"] > STANDBY_RATIO * baseline_plug:
        tips.append(
            {
                "floor": floor,
                "type": "standby_load",
                "priority": "medium",
                "message": (
                    f"Floor {floor} occupancy is near zero but plug load is {latest['plug_kwh']:.2f} kWh, "
                    f"well above its typical {baseline_plug:.2f} kWh - likely standby/phantom draw worth auditing."
                ),
            }
        )

    forecast_7d = forecasts.get("7d")
    if forecast_7d and forecast_7d.get("naive_persistence"):
        growth = (forecast_7d["predicted"] - forecast_7d["naive_persistence"]) / max(
            forecast_7d["naive_persistence"], 1e-6
        )
        if growth > GROWTH_RATIO:
            tips.append(
                {
                    "floor": floor,
                    "type": "capacity_review",
                    "priority": "medium",
                    "message": (
                        f"Floor {floor}'s 7-day forecast is {growth * 100:.0f}% above the naive baseline - "
                        "load is trending up. Worth a capacity/demand-response review."
                    ),
                }
            )

    if open_anomaly_count > 0:
        tips.append(
            {
                "floor": floor,
                "type": "inspect_anomaly",
                "priority": "high",
                "message": (
                    f"{open_anomaly_count} unresolved anomaly alert(s) on Floor {floor} in the recent window - "
                    "inspect for equipment faults or unauthorised load."
                ),
            }
        )

    return tips


def get_recommendations() -> list[dict]:
    tips = []
    for floor in FLOORS:
        df = readings_df(floor)
        if df.empty:
            continue
        floor_forecasts = {h: f for h in ("24h", "7d") if (f := forecasts.get_forecast(floor, h))}
        open_count = len(anomalies.get_anomalies(floor=floor, status="open"))
        tips.extend(build_recommendations(floor, df, floor_forecasts, open_count))
    return tips
