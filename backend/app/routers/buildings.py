from fastapi import APIRouter

from app.services import buildings

router = APIRouter(prefix="/buildings", tags=["buildings"])


@router.get("")
def list_buildings():
    return buildings.get_buildings()
