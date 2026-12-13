from __future__ import annotations

from sqlalchemy import select

from app.db import Building, session_scope


def get_buildings() -> list[dict]:
    with session_scope() as session:
        rows = session.execute(select(Building)).scalars().all()
    return [{"id": r.id, "name": r.name, "city": r.city, "floors": r.floors, "timezone": r.timezone} for r in rows]
