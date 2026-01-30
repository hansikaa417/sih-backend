import os
import psycopg2
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from pymannkendall import sens_slope

DB_HOST = os.getenv("PGHOST")
DB_NAME = os.getenv("PGDATABASE")
DB_USER = os.getenv("PGUSER")
DB_PASS = os.getenv("PGPASS")

TREND_IMAGE_DIR = "static/trend_images"
CSV_PATH = "ml/trend/gw_2018_2024.csv"


# --------------------------------------------------------
# DB CONNECTION
# --------------------------------------------------------
def get_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS
    )


# --------------------------------------------------------
# LOAD CSV (2018–2024)
# --------------------------------------------------------
def load_csv_data():
    df = pd.read_csv(CSV_PATH)

    df = df.rename(columns={
        "dataValue": "data_value",
        "dataTime": "date"
    })

    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    df["data_value"] = df["data_value"].astype(float)
    df["data_value"] = df["data_value"].apply(lambda x: -abs(x))

    return df[["state", "district", "date", "data_value"]]


# --------------------------------------------------------
# LOAD DB DATA (2024–2025)
# --------------------------------------------------------
def load_db_data(state, district):
    conn = get_connection()

    query = """
        SELECT r.data_time, r.data_value, m.state, m.district
        FROM groundwater_readings r
        JOIN station_metadata_gw m ON r.station_code = m.station_code
        WHERE m.state = %s AND m.district = %s
    """

    df = pd.read_sql(query, conn, params=[state, district])
    conn.close()

    df = df.rename(columns={"data_time": "date"})

    df["date"] = pd.to_datetime(df["date"], utc=True).dt.tz_convert(None)

    df["data_value"] = df["data_value"].apply(lambda x: -abs(float(x)))

    return df[["state", "district", "date", "data_value"]]


# --------------------------------------------------------
# SEASON CLASSIFICATION
# --------------------------------------------------------
def classify_season(date):
    m = date.month
    if m in [12, 1, 2]: return "Winter"
    if m in [3, 4, 5]: return "Summer"
    if m in [6, 7, 8, 9]: return "Monsoon"
    return "Post-Monsoon"


SEASON_COLORS = {
    "Winter": "blue",
    "Summer": "orange",
    "Monsoon": "green",
    "Post-Monsoon": "red"
}


def aggregate_daily(df):
    return df.groupby(["state", "district", "date"])["data_value"].sum().reset_index()


def aggregate_seasonally(df):
    df["year"] = df["date"].dt.year
    df["season"] = df["date"].apply(classify_season)

    return (
        df.groupby(["state", "district", "year", "season"])["data_value"]
        .mean()
        .reset_index()
    )


def calculate_slope(series):
    series = series.dropna()
    if len(series) < 4:
        return None
    return sens_slope(series.values).slope


# --------------------------------------------------------
# GRAPH GENERATION
# --------------------------------------------------------
def plot_district(df, state, district):
    dist_df = df[(df["district"] == district)]

    plt.figure(figsize=(12, 6))

    for season in SEASON_COLORS:
        ss = dist_df[dist_df["season"] == season]
        plt.plot(
            ss["year"],
            ss["data_value"],
            marker="o",
            color=SEASON_COLORS[season],
            label=season
        )

    slope = calculate_slope(dist_df["data_value"])

    plt.title(f"Groundwater Trend ({district}, {state})")
    plt.xlabel("Year")
    plt.ylabel("Groundwater Level (m)")
    plt.legend()

    if slope is not None:
        plt.figtext(0.15, -0.05, f"Sen’s Slope: {slope:.4f} m/year", fontsize=12)

    os.makedirs(TREND_IMAGE_DIR, exist_ok=True)
    image_path = f"{TREND_IMAGE_DIR}/trend_{state}_{district}.png"

    plt.tight_layout()
    plt.savefig(image_path, dpi=300)
    plt.close()

    return image_path, slope


# --------------------------------------------------------
# PUBLIC FUNCTION USED BY FASTAPI
# --------------------------------------------------------
def generate_trend(state, district):
    csv_df = load_csv_data()
    db_df = load_db_data(state, district)

    full_df = pd.concat([csv_df, db_df], ignore_index=True)

    full_df = full_df[(full_df["state"] == state) & (full_df["district"] == district)]

    if full_df.empty:
        return None

    daily_df = aggregate_daily(full_df)
    seasonal_df = aggregate_seasonally(daily_df)

    image_path, slope = plot_district(seasonal_df, state, district)

    return {
        "image_path": image_path,
        "slope": slope,
        "state": state,
        "district": district
    }
