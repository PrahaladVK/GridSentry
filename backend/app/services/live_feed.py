"""Keeps the dashboard live after the dataset's real timeline ends.

Each tick adds the next hour for every floor by replaying that floor's own reading from
a week earlier, with a little noise, so the weekly pattern carries on.
"""

from __future__ import annotations

import random
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import FLOORS
from app.db import Reading, session_scope
from app.services import forecasts

REPLAY_FROM = timedelta(days=7)
ENERGY_NOISE = 0.03  # relative standard deviation
TEMP_NOISE_C = 0.4
HUMIDITY_NOISE_PCT = 1.5


def _with_noise(kwh: float) -> float:
    return max(0.0, round(kwh * (1 + random.gauss(0, ENERGY_NOISE)), 4))


def _latest(session: Session, building_id: str, floor: int) -> Reading | None:
    return session.execute(
        select(Reading)
        .where(Reading.building_id == building_id, Reading.floor == floor)
        .order_by(Reading.ts.desc())
        .limit(1)
    ).scalar_one_or_none()


def _at(session: Session, building_id: str, floor: int, ts) -> Reading | None:
    return session.execute(
        select(Reading).where(Reading.building_id == building_id, Reading.floor == floor, Reading.ts == ts)
    ).scalar_one_or_none()


def _next_reading(building_id: str, floor: int, ts, source: Reading) -> Reading:
    return Reading(
        building_id=building_id,
        floor=floor,
        ts=ts,
        total_kwh=_with_noise(source.total_kwh),
        hvac_kwh=_with_noise(source.hvac_kwh),
        lighting_kwh=_with_noise(source.lighting_kwh),
        plug_kwh=_with_noise(source.plug_kwh),
        elevator_kwh=_with_noise(source.elevator_kwh),
        outdoor_temp_c=round(source.outdoor_temp_c + random.gauss(0, TEMP_NOISE_C), 2),
        humidity_pct=float(min(100, max(0, source.humidity_pct + random.gauss(0, HUMIDITY_NOISE_PCT)))),
        occupancy=source.occupancy,
        is_injected_anomaly=False,
    )


def ingest_next_tick(building_id: str) -> int:
    """Add the next hourly reading for each floor. Returns how many were added."""
    added = 0
    with session_scope() as session:
        for floor in FLOORS:
            last = _latest(session, building_id, floor)
            if last is None:
                continue
            next_ts = last.ts + timedelta(hours=1)
            # Fall back to the latest reading if the week-old one is missing.
            source = _at(session, building_id, floor, next_ts - REPLAY_FROM) or last
            session.add(_next_reading(building_id, floor, next_ts, source))
            added += 1
        session.commit()
    if added:
        forecasts.clear_cache()
    return added
