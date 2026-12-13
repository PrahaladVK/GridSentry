"""Trained ensembles, kept in memory and saved to disk so they survive a restart."""

from __future__ import annotations

import logging

import joblib

from app.config import MODEL_DIR

log = logging.getLogger(__name__)

_cache: dict[tuple[int, str], dict] = {}


def _path(floor: int, horizon: str) -> str:
    return str(MODEL_DIR / f"floor{floor}_{horizon}.joblib")


def save(floor: int, horizon: str, bundle: dict) -> None:
    _cache[(floor, horizon)] = bundle
    try:
        joblib.dump(bundle, _path(floor, horizon))
    except Exception as exc:  # disk full, permissions, a bundle that can't be pickled
        # The in-memory copy still serves forecasts until the next restart.
        log.warning("could not save model floor%s_%s: %s", floor, horizon, exc)


def load(floor: int, horizon: str) -> dict | None:
    """The model for a floor and horizon, or None if it hasn't been trained yet."""
    key = (floor, horizon)
    if key not in _cache:
        try:
            _cache[key] = joblib.load(_path(floor, horizon))
        except Exception:  # missing, half-written or from an incompatible version
            return None
    return _cache[key]


def remember(floor: int, horizon: str, bundle: dict) -> None:
    """Use a bundle without writing it to disk (tests)."""
    _cache[(floor, horizon)] = bundle
