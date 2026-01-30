import numpy as np
import pandas as pd
import psycopg2
from datetime import datetime, timedelta
from sklearn.linear_model import LinearRegression
from psycopg2.extras import RealDictCursor

DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "sih_final"
DB_USER = "postgres"
DB_PASS = "water123"

def db():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT,
        dbname=DB_NAME, user=DB_USER, password=DB_PASS
    )

def fetch_daily_series(table, value_column, district, date_column):
    conn = db()

    # ---- CASE 1: groundwater_readings (JOIN with station_metadata_gw)
    if table == "groundwater_readings":
        q = f"""
            SELECT 
                g.{date_column}::date AS date,
                g.{value_column}::float AS val
            FROM groundwater_readings g
            LEFT JOIN station_metadata_gw s
                ON g.station_code = s.station_code
            WHERE s.district = %s
            ORDER BY g.{date_column}
        """
        df = pd.read_sql(q, conn, params=[district])
    
    # ---- CASE 2: rainfall_readings (NO JOIN, column = district)
    elif table == "rainfall_readings":
        q = f"""
            SELECT 
                {date_column}::date AS date,
                {value_column}::float AS val
            FROM rainfall_readings
            WHERE district = %s
            ORDER BY {date_column}
        """
        df = pd.read_sql(q, conn, params=[district])

    # ---- CASE 3: evapotranspiration_readings (NO JOIN, column = district_name)
    elif table == "evapotranspiration_readings":
        q = f"""
            SELECT 
                {date_column}::date AS date,
                {value_column}::float AS val
            FROM evapotranspiration_readings
            WHERE district_name = %s
            ORDER BY {date_column}
        """
        df = pd.read_sql(q, conn, params=[district])

    else:
        conn.close()
        raise ValueError(f"Unknown table: {table}")

    conn.close()

    if df.empty:
        return pd.DataFrame(columns=["date", "val"])

    df = df.groupby("date")["val"].mean().reset_index()
    return df


def compute_trend(series):
    """Linear regression slope."""
    if len(series) < 5:
        return 0.0
    X = np.arange(len(series)).reshape(-1, 1)
    y = series.values
    lr = LinearRegression().fit(X, y)
    return float(lr.coef_[0])

def generate_classification_features(state, district):
    """Return 4 features needed for classification."""
    # 1. Fetch all three series:
    gwl = fetch_daily_series("groundwater_readings", "data_value", district, "data_time")
    rain = fetch_daily_series("rainfall_readings", "data_value", district, "data_time")
    et = fetch_daily_series("evapotranspiration_readings", "data_value", district, "data_date")

    if gwl.empty:
        raise ValueError("No GWL data for district")

    # Align by date
    df = pd.merge(gwl, rain, on="date", how="left", suffixes=("_gwl", "_rain"))
    df = pd.merge(df, et, on="date", how="left")
    df = df.rename(columns={"val": "et"})

    df["rain"] = df["val_rain"].fillna(0)
    df["et"] = df["et"].fillna(0)

    # Feature 1: GWL Average
    gwl_avg = df["val_gwl"].mean()

    # Feature 2: Trend slope
    trend_slope = compute_trend(df["val_gwl"])

    # Feature 3: Rainfall average
    rainfall_avg = df["rain"].mean()

    # Feature 4: Recharge average (rainfall - ET)
    recharge_avg = (df["rain"] - df["et"]).mean()

    return {
        "gwl_avg": gwl_avg,
        "trend_slope": trend_slope,
        "rainfall_avg": rainfall_avg,
        "recharge_avg": recharge_avg,
    }
