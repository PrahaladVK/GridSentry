from fastapi import APIRouter, HTTPException

from app.schemas import AnomalyStatusUpdate
from app.services import anomalies

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("")
def list_anomalies(floor: int | None = None, status: str | None = None, limit: int = 100):
    return anomalies.get_anomalies(floor=floor, status=status, limit=limit)


@router.get("/evaluation")
def anomaly_evaluation():
    return anomalies.latest_anomaly_evals()


@router.patch("/{anomaly_id}")
def update_anomaly(anomaly_id: int, payload: AnomalyStatusUpdate):
    if payload.status not in anomalies.STATUSES:
        raise HTTPException(400, f"status must be one of {', '.join(anomalies.STATUSES)}")
    if not anomalies.update_anomaly_status(anomaly_id, payload.status):
        raise HTTPException(404, "anomaly not found")
    return {"id": anomaly_id, "status": payload.status}
