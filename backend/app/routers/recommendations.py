from fastapi import APIRouter

from app.services import recommendation

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("")
def recommendations():
    return recommendation.get_recommendations()
