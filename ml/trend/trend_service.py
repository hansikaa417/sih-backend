import os
import psycopg2
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

DB_HOST = os.getenv("PGHOST")
DB_NAME = os.getenv("PGDATABASE")
DB_USER = os.getenv("PGUSER")
DB_PASS = os.getenv("PGPASS")

TREND_IMAGE_DIR = "static/trend_images"


def get_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS
    )


def fetch_groundwater_data(state, district, days):
    conn = get_connection()
    cursor = conn.cursor()

    # 1️⃣ First → aggregate across stations per timestamp
    # 2️⃣ Then → aggregate again to get DAILY mean
    query = """
        SELECT 
            DATE(r.data_time) AS day,
            AVG(r.data_value) AS daily_mean
        FROM groundwater_readings r
        INNER JOIN station_metadata_gw m
            ON r.station_code = m.station_code
        WHERE m.state = %s
          AND m.district = %s
          AND r.data_time >= NOW() - INTERVAL '%s days'
        GROUP BY DATE(r.data_time)
        ORDER BY day ASC;
    """

    cursor.execute(query, (state, district, days))
    rows = cursor.fetchall()
    conn.close()

    # Convert positive → negative
    data = [(day, -abs(avg_val)) for day, avg_val in rows]

    return data


def generate_trend_graph(data, title, filename):
    if not data:
        return None

    dates = [row[0] for row in data]
    values = [row[1] for row in data]

    plt.figure(figsize=(10, 5))
    plt.plot(dates, values, marker="o")
    plt.title(title)
    plt.xlabel("Date")
    plt.ylabel("Groundwater Level (Daily Mean • Negative Values)")
    plt.grid(True)

    full_path = os.path.join(TREND_IMAGE_DIR, filename)
    plt.savefig(full_path, dpi=150, bbox_inches="tight")
    plt.close()

    return full_path
