# backend/ml/alerts/alert_service.py

import os
import psycopg2
import numpy as np
from datetime import datetime, timezone


# -------------------------------------------
# DB CONNECTION
# -------------------------------------------
def get_db_conn():
    return psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        database=os.getenv("PGDATABASE", "sih_final"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASS", os.getenv("PGPASSWORD", "water123"))
    )


# -------------------------------------------
# 1) FETCH STATIONS FOR A DISTRICT
# -------------------------------------------
def fetch_stations_for_district(state: str, district: str):
    query = """
        SELECT station_code, station_name, aquifer_type, well_depth
        FROM station_metadata_gw
        WHERE state = %s AND district = %s;
    """
    conn = get_db_conn()
    try:
        cur = conn.cursor()
        cur.execute(query, (state, district))
        rows = cur.fetchall()
        cur.close()

        return [
            {
                "station_code": r[0],
                "station_name": r[1],
                "aquifer_type": r[2],
                "well_depth": r[3]
            }
            for r in rows
        ]
    finally:
        conn.close()


# -------------------------------------------
# 2) FETCH CURRENT LEVEL + LAST 7 DAYS
# -------------------------------------------
def fetch_gwl_for_station(station_code: str):
    sql_latest = """
        SELECT data_time, data_value
        FROM groundwater_latest
        WHERE station_code = %s
        ORDER BY data_time DESC
        LIMIT 1;
    """

    sql_7day = """
        SELECT data_time, data_value
        FROM groundwater_readings
        WHERE station_code = %s
          AND data_time >= NOW() - INTERVAL '7 days'
        ORDER BY data_time ASC;
    """

    conn = get_db_conn()
    try:
        cur = conn.cursor()

        cur.execute(sql_latest, (station_code,))
        row = cur.fetchone()
        current_gwl = float(row[1]) if row else None
        current_time = row[0] if row else None

        cur.execute(sql_7day, (station_code,))
        history = [(r[0], float(r[1])) for r in cur.fetchall()]

        cur.close()
        return current_gwl, current_time, history
    finally:
        conn.close()


# -------------------------------------------
# 3) COMPUTE 7-DAY SLOPE
# -------------------------------------------
def compute_slope(history):
    if len(history) < 2:
        return None

    times = np.array([
        (t - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds() / 86400
        for (t, _v) in history
    ])
    values = np.array([v for (_t, v) in history])

    slope, _ = np.polyfit(times, values, 1)
    return float(slope)  # m/day


# -------------------------------------------
# 4) HEURISTIC STATUS BASED ON GWL + SLOPE
# -------------------------------------------
def classify_gwl(current_gwl, slope):
    if current_gwl is None:
        return "unknown"

    if current_gwl > 25:
        return "over_exploited"
    if current_gwl > 20:
        return "critical"
    if current_gwl > 15:
        return "semi_critical"

    # slope: positive = going deeper (worse)
    if slope is not None:
        if slope > 0.01:
            return "critical"
        if slope > 0.003:
            return "semi_critical"
        if slope < -0.01:
            return "safe"

    return "safe"


# -------------------------------------------
# 5) HEURISTIC RECHARGE RATE
# -------------------------------------------
def estimate_recharge(slope):
    if slope is None:
        return 5.0
    if slope < -0.02:
        return 30.0
    if slope < -0.005:
        return 10.0
    if slope > 0.02:
        return 0.0
    return 5.0


# -------------------------------------------
# 6) GENERATE ALERT BLOCK FOR ONE STATION
# -------------------------------------------
def build_station_alert(
    station, current_gwl, current_time, slope, status, recharge, state, district
):
    return {
        "station_code": station["station_code"],
        "station_name": station["station_name"],
        "aquifer_type": station["aquifer_type"],
        "current_gwl_m": current_gwl,
        "current_time": str(current_time),
        "slope_m_per_day": slope,
        "gwl_status": status,
        "recharge_mm_per_day": recharge,
        "policy_maker": {
            "status": status,
            "suggestion": "Implement water-saving schemes",
        },
        "farmer": {
            "status": status,
            "action": "Optimize irrigation schedule"
        },
        "researcher": {
            "slope_m_per_day": slope,
            "interpretation": (
                "Declining" if slope and slope > 0.01
                else "Water Recovering" if slope and slope < -0.01
                else "Stable"
            )
        },
        "citizen": {
            "water_status": status,
            "tip": "Practice water conservation"
        }
    }


# -------------------------------------------
# 7) MAIN — DISTRICT LEVEL ALERT ENGINE
# -------------------------------------------
def generate_alerts_for_district(state: str, district: str):
    stations = fetch_stations_for_district(state, district)

    station_alerts = []
    gwls = []
    slopes = []
    statuses = []

    for st in stations:
        current, time, history = fetch_gwl_for_station(st["station_code"])
        slope = compute_slope(history)
        status = classify_gwl(current, slope)
        recharge = estimate_recharge(slope)

        station_alerts.append(
            build_station_alert(
                st, current, time, slope, status, recharge, state, district
            )
        )

        if current is not None:
            gwls.append(current)
        if slope is not None:
            slopes.append(slope)
        statuses.append(status)

    # district summary
    summary = {
        "state": state,
        "district": district,
        "num_stations": len(station_alerts),
        "median_gwl": float(np.median(gwls)) if gwls else None,
        "avg_slope": float(np.mean(slopes)) if slopes else None,
        "predominant_status": max(set(statuses), key=statuses.count) if statuses else None
    }

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "district_summary": summary,
        "stations": station_alerts
    }
