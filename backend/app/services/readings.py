"""Meter readings, loaded from the database as one DataFrame per floor."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import select

from app.config import BUILDING_ID
from app.db import Reading, session_scope

READING_COLUMNS = (
    "ts",
    "floor",
    "total_kwh",
    "hvac_kwh",
    "lighting_kwh",
    "plug_kwh",
    "elevator_kwh",
    "outdoor_temp_c",
    "humidity_pct",
    "occupancy",
)


def readings_df(floor: int) -> pd.DataFrame:
    """Every reading for one floor, oldest first."""
    with session_scope() as session:
        rows = (
            session.execute(
                select(Reading).where(Reading.building_id == BUILDING_ID, Reading.floor == floor).order_by(Reading.ts)
            )
            .scalars()
            .all()
        )
    return pd.DataFrame([{col: getattr(r, col) for col in READING_COLUMNS} for r in rows])
