from fastapi import APIRouter, HTTPException
from .trend_service import fetch_groundwater_data, generate_trend_graph
import uuid

router = APIRouter(prefix="/trend", tags=["Trend Analysis"])


@router.get("/weekly")
def weekly_trend(state: str, district: str):
    data = fetch_groundwater_data(state, district, days=7)

    if not data:
        raise HTTPException(status_code=404, detail="No data found for last 7 days")

    filename = f"trend_weekly_{uuid.uuid4()}.png"
    path = generate_trend_graph(
        data,
        title=f"Groundwater Trend - 7 Days ({state}, {district})",
        filename=filename,
    )

    return {"image_url": path}


@router.get("/monthly")
def monthly_trend(state: str, district: str):
    data = fetch_groundwater_data(state, district, days=30)

    if not data:
        raise HTTPException(status_code=404, detail="No data found for last 30 days")

    filename = f"trend_monthly_{uuid.uuid4()}.png"
    path = generate_trend_graph(
        data,
        title=f"Groundwater Trend - Monthly ({state}, {district})",
        filename=filename,
    )

    return {"image_url": path}
