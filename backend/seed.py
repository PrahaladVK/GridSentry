from app.config import BUILDING_CITY, BUILDING_ID, BUILDING_NAME, BUILDING_TIMEZONE, FLOORS
from app.data.real_dataset import build_readings
from app.db import Building, Reading, init_db, session_scope
from app.services.anomalies import run_anomaly_scan
from app.services.readings import READING_COLUMNS
from app.services.training import train_all_models


def _add_building(session) -> None:
    if session.get(Building, BUILDING_ID) is None:
        session.add(
            Building(
                id=BUILDING_ID, name=BUILDING_NAME, city=BUILDING_CITY, floors=len(FLOORS), timezone=BUILDING_TIMEZONE
            )
        )
        session.commit()


MEASURED_COLUMNS = [col for col in READING_COLUMNS if col not in ("ts", "floor", "occupancy")]


def _reading_row(row) -> dict:
    return {
        "building_id": BUILDING_ID,
        "floor": int(row.floor),
        "ts": row.ts.to_pydatetime(),
        **{col: float(getattr(row, col)) for col in MEASURED_COLUMNS},
        "occupancy": int(row.occupancy),
        "is_injected_anomaly": bool(row.is_injected_anomaly),
    }


def _add_readings(session) -> None:
    count = session.query(Reading).count()
    if count > 0:
        print(f"Readings already present ({count} rows) - skipping generation.")
        return
    print("Loading the real UCI Appliances Energy Prediction dataset (downloading on first run)...")
    df = build_readings()
    print(f"Generated {len(df)} rows across {len(FLOORS)} floors.")
    print("Writing to database...")
    session.bulk_insert_mappings(Reading, [_reading_row(row) for row in df.itertuples()])
    session.commit()


def seed():
    print("Initializing database...")
    init_db()
    with session_scope() as session:
        _add_building(session)
        _add_readings(session)

    print("Training forecasting ensembles (GRU + XGBoost) for every floor and horizon...")
    summaries = train_all_models(BUILDING_ID)
    for s in summaries:
        print(f"  floor {s['floor']:>2}  {s['horizon']:>4}  RMSE={s['rmse']}  MAE={s['mae']}  MAPE={s['mape']}%")

    print("Running initial anomaly scan...")
    n = run_anomaly_scan(BUILDING_ID)
    print(f"Flagged {n} anomalies.")

    print("Done. Start the API with: python -m uvicorn app.main:app --reload")


if __name__ == "__main__":
    seed()
