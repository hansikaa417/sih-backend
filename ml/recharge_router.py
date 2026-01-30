import io
import os
import matplotlib.pyplot as plt
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from datetime import datetime

from .recharge_weekly_service import RechargeWeeklyService
from .db_utils import get_connection


IMAGE_DIR = "static/trend_images"

router = APIRouter(prefix="/recharge", tags=["Recharge Trend"])


@router.get("/week-trend")
def recharge_week_trend(state: str, district: str):
    conn = get_connection()
    service = RechargeWeeklyService(conn)

    df = service.process(state, district)
    conn.close()

    if df is None or df.empty:
        raise HTTPException(status_code=404, detail="No data found for district")

    # Plot graph
    plt.figure(figsize=(10, 5))
    plt.plot(df["date"], df["recharge_mm_day"], marker="o")
    plt.xlabel("Date")
    plt.ylabel("Recharge (mm/day)")
    plt.title(f"7-Day Recharge Trend - {district}, {state}")
    plt.grid(True)

    # ---------- SAVE PNG LOCALLY ----------
    if not os.path.exists(IMAGE_DIR):
        os.makedirs(IMAGE_DIR)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"recharge_trend_{state}_{district}_{timestamp}.png"
    filepath = os.path.join(IMAGE_DIR, filename)

    plt.savefig(filepath, format="png")
    plt.close()

    # ---------- RETURN PNG TO FRONTEND ALSO ----------
    return FileResponse(
        filepath,
        media_type="image/png",
        filename=filename
    )
