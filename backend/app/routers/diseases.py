from fastapi import APIRouter, Depends, Query
from typing import Literal

from app.routers.auth import get_current_user
from app.services.disease_catalog import catalog_summary, search_catalog, search_count

router = APIRouter(prefix="/api/diseases", tags=["Disease & Symptom Reference"], dependencies=[Depends(get_current_user)])


@router.get("")
def list_disease_references(
    search: str = Query("", max_length=160, description="Disease name or symptom phrase"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    sort: Literal["common", "name"] = "common",
):
    """Search the locally bundled, CSV-derived reference catalog."""
    return {**catalog_summary(), "total_results": search_count(search), "offset": offset, "sort": sort, "results": search_catalog(search, limit, offset, sort)}

