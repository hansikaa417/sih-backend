# ml/recharge_weekly_service.py

import psycopg2
import numpy as np
import pandas as pd
from datetime import timedelta
from .recharge_model import RechargeModel
from .recharge_classes import get_recharge_features


class RechargeWeeklyService:

    def __init__(self, conn):
        self.conn = conn
        self.model = RechargeModel()

    def get_station_codes(self, state, district):
        query = """
            SELECT station_code, aquifer_type
            FROM station_metadata_gw
            WHERE state = %s AND district = %s;
        """
        cur = self.conn.cursor()
        cur.execute(query, (state, district))
        rows = cur.fetchall()
        cur.close()
        return [{"station_code": r[0], "aquifer_type": r[1]} for r in rows]

    def get_latest_date_for_station(self, station_code):
        q = """
            SELECT data_time
            FROM groundwater_latest
            WHERE station_code = %s
            ORDER BY data_time DESC
            LIMIT 1;
        """
        cur = self.conn.cursor()
        cur.execute(q, (station_code,))
        row = cur.fetchone()
        cur.close()
        return row[0] if row else None

    def get_7day_readings(self, station_code, ref_date):
        start = (ref_date - timedelta(days=7)).date()
        end = ref_date.date()

        q = """
            SELECT data_time, data_value
            FROM groundwater_readings
            WHERE station_code = %s
              AND DATE(data_time) BETWEEN %s AND %s
            ORDER BY data_time ASC;
        """
        cur = self.conn.cursor()
        cur.execute(q, (station_code, start, end))
        rows = cur.fetchall()
        cur.close()

        df = pd.DataFrame(rows, columns=["data_time", "gwl"])
        if df.empty:
            return None

        # Aggregate to ONE VALUE PER DAY (mean)
        df["date"] = df["data_time"].dt.date
        df = df.groupby("date")["gwl"].mean().reset_index()

        return df

    def compute_recharge(self, df, aquifer_type):
        recharge_values = []
        for _, row in df.iterrows():
            gwl = row["gwl"]
            features = get_recharge_features(gwl, aquifer_type)
            recharge = self.model.predict(features)
            recharge_values.append({
                "date": row["date"],
                "recharge_mm_day": recharge
            })
        return recharge_values

    def aggregate_district(self, all_station_results):
        df = pd.DataFrame(all_station_results)

        if df.empty:
            return None

        # GROUP BY DATE → MEAN recharge of all stations in district
        df = df.groupby("date")["recharge_mm_day"].mean().reset_index()
        return df

    def process(self, state, district):
        stations = self.get_station_codes(state, district)
        if not stations:
            return None

        all_records = []

        for s in stations:
            ref_date = self.get_latest_date_for_station(s["station_code"])
            if not ref_date:
                continue

            df = self.get_7day_readings(s["station_code"], ref_date)
            if df is None:
                continue

            recharge_list = self.compute_recharge(df, s["aquifer_type"])
            for r in recharge_list:
                all_records.append(r)

        return self.aggregate_district(all_records)
