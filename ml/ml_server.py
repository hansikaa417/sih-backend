
# backend/ml/ml_server.py
import os
import pickle
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
load_dotenv()

from pydantic import BaseModel
from fastapi.responses import FileResponse
from ml.trend.sens_slope import generate_trend

from typing import Optional, Dict, Any

from .alerts.alert_service import build_station_alert


# Import aquifer classifier + feature engineering (these must exist in the same folder)
from ml.aquifer_classifier import AquiferClassifier
from ml.features_engineering import generate_all_features

# NEW ✔️ IMPORT CLASSIFICATION MODEL
from ml.classification_model import classify_location

#trend analysis graph
from ml.trend.trend_router import router as trend_router
from .alerts.alert_service import generate_alerts_for_district


# ===========
# Configuration
# ===========
DB_HOST = os.getenv("PG_HOST", "localhost")
DB_PORT = int(os.getenv("PG_PORT", 5432))
DB_NAME = os.getenv("PG_DB", "sih_final")
DB_USER = os.getenv("PG_USER", "postgres")
DB_PASS = os.getenv("PG_PASS", "water123")

LOOKBACK_DAYS = int(os.getenv("GW_LOOKBACK_DAYS", 365))
MAX_DATE_DIFF = int(os.getenv("MAX_DATE_DIFF", 7))

# Models directory (relative to this file)
BASE_DIR = os.path.dirname(__file__)
MODELS_DIR = os.path.join(BASE_DIR, "models")

# Expected PKL names (one per aquifer type)
PKL_BY_AQUIFER = {
    "alluvial": os.path.join(MODELS_DIR, "gw_recharge_alluvial.pkl"),
    "hard_rock": os.path.join(MODELS_DIR, "gw_recharge_hard_rock.pkl"),
    "coastal": os.path.join(MODELS_DIR, "gw_recharge_coastal.pkl"),
}

# ===========
# FastAPI init
# ===========
app = FastAPI(title="SIH ML API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files (trend graphs)
app.mount("/static", StaticFiles(directory="static"), name="static")

from .trend.trend_router import router as trend_router  
from .recharge_router import router as recharge_router

app.include_router(trend_router)
app.include_router(recharge_router)

# ===========
# Request models
# ===========
class RechargeReq(BaseModel):
    state: str
    district: str


class GWLRequest(BaseModel):
    days: int = 30

class ClassifyReq(BaseModel):
    state: str
    district: str

class GWLForecastReq(BaseModel):
    state: str
    district: str
    days: int 

class TrendRequest(BaseModel):
    state: str
    district: str

class AlertsRequest(BaseModel):
    station_code: str
    state: str
    district: str
    aquifer_type: str
    # optional: user may provide these to avoid DB/model requirements
    current_gwl: Optional[float] = None
    gwl_status: Optional[str] = None
    classification_features: Optional[Dict[str, Any]] = None
    recharge_features: Optional[Dict[str, Any]] = None

class DistrictAlertsRequest(BaseModel):
    state: str
    district: str

# ===========
# Database connection helper
# ===========
def get_db_conn():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASS, dbname=DB_NAME
    )


# ===========
# Data fetchers (daily aggregated)
# ===========


def fetch_gwl(district, lookback_days=LOOKBACK_DAYS):
    since = (datetime.now() - timedelta(days=lookback_days)).isoformat()
    sql = """
        SELECT g.data_time, s.district, g.data_value
        FROM groundwater_readings g
        LEFT JOIN station_metadata_gw s
          ON g.station_code = s.station_code
        WHERE s.district = %s AND g.data_time >= %s
        ORDER BY g.data_time
    """
    conn = get_db_conn()
    try:
        df = pd.read_sql(sql, conn, params=(district, since))
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["district", "date", "gwl"])

    df["date"] = pd.to_datetime(df["data_time"]).dt.floor("D")
    daily = df.groupby("date")["data_value"].mean().reset_index()
    daily["district"] = district
    daily = daily.rename(columns={"data_value": "gwl"})
    return daily[["district", "date", "gwl"]]


def fetch_rainfall(district, lookback_days=LOOKBACK_DAYS):
    since = (datetime.now() - timedelta(days=lookback_days)).isoformat()
    sql = """
        SELECT data_time, district, data_value
        FROM rainfall_readings
        WHERE district = %s AND data_time >= %s
        ORDER BY data_time
    """
    conn = get_db_conn()
    try:
        df = pd.read_sql(sql, conn, params=(district, since))
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["district", "date", "rainfall"])

    df["date"] = pd.to_datetime(df["data_time"]).dt.floor("D")
    daily = df.groupby("date")["data_value"].sum().reset_index()
    daily["district"] = district
    daily = daily.rename(columns={"data_value": "rainfall"})
    return daily[["district", "date", "rainfall"]]


def fetch_et(district, lookback_days=LOOKBACK_DAYS):
    since = (datetime.now() - timedelta(days=lookback_days)).isoformat()
    sql = """
        SELECT data_date, district_name, data_value
        FROM evapotranspiration_readings
        WHERE district_name = %s AND data_date >= %s
        ORDER BY data_date
    """
    conn = get_db_conn()
    try:
        df = pd.read_sql(sql, conn, params=(district, since))
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["district", "date", "et"])

    df["date"] = pd.to_datetime(df["data_date"]).dt.floor("D")
    daily = df.groupby("date")["data_value"].mean().reset_index()
    daily["district"] = district
    daily = daily.rename(columns={"data_value": "et"})
    return daily[["district", "date", "et"]]


# ===========
# Nearest-date merge helper
# ===========
def merge_nearest(primary_df, other_df, col_name):
    """
    For every row in primary_df (assumed sorted by date and unique index),
    find the nearest date in other_df and copy the value of col_name into a new column.
    If no close date within MAX_DATE_DIFF, leave NaN.
    """
    if primary_df is None:
        raise ValueError("primary_df is None")
    primary = primary_df.copy().reset_index(drop=True)
    primary[col_name] = np.nan

    if other_df is None or other_df.empty:
        return primary

    # make sure other_df contains the requested column
    if col_name not in other_df.columns:
        # attempt to rename if it is a known mapping
        # but for safety raise
        raise ValueError(f"other_df missing column '{col_name}'")

    pdates = primary["date"].values.astype("datetime64[D]")
    odates = other_df["date"].values.astype("datetime64[D]")
    ovalues = other_df[col_name].values

    # For safety, if odates empty
    if len(odates) == 0:
        return primary

    # iterate with index positions (not index labels)
    for i in range(len(pdates)):
        pdate = pdates[i]
        diffs = np.abs((odates - pdate).astype("timedelta64[D]").astype(int))
        min_idx = int(np.argmin(diffs))
        if diffs[min_idx] <= MAX_DATE_DIFF:
            primary.at[i, col_name] = ovalues[min_idx]
        else:
            primary.at[i, col_name] = np.nan

    return primary


# ===========
# Model loader helper
# ===========
def load_model(aquifer_type):
    """
    Load the PKL for an aquifer type and return a normalized package dict:
        {
            "model": <model object>,
            "scaler": <scaler or None>,
            "feature_cols": [...],
            "specific_yield": float
        }
    """
    aquifer_type = aquifer_type.lower()
    if aquifer_type not in PKL_BY_AQUIFER:
        raise HTTPException(400, f"No PKL mapping for aquifer type '{aquifer_type}'")

    pkl_path = PKL_BY_AQUIFER[aquifer_type]
    if not os.path.exists(pkl_path):
        raise HTTPException(500, f"Model file not found: {pkl_path}")

    # ensure AquiferClassifier class is importable for unpickling if referenced
    # (we imported aquifer_classifier at top)

    # Try to load with latin1 (compat)
    with open(pkl_path, "rb") as f:
        try:
            package = pickle.load(f, encoding="latin1")
        except Exception:
            # fallback to strict loads
            f.seek(0)
            data = f.read()
            package = pickle.loads(data)

    # package may be:
    # - a dict containing keys 'model','scaler','feature_cols','specific_yield'
    # - or directly a model object (less likely)
    model = None
    scaler = None
    feature_cols = None
    specific_yield = None

    if isinstance(package, dict):
        model = package.get("model", None)
        scaler = package.get("scaler", None)
        feature_cols = package.get("feature_cols", None)
        specific_yield = package.get("specific_yield", None)
        # In training pipeline you saved 'specific_yield' earlier; if not, fallback to classifier
    else:
        # not a dict: assume it's a model
        model = package

    # Fallbacks
    if model is None:
        raise HTTPException(500, "Loaded package does not contain 'model'")

    if feature_cols is None:
        # fallback to minimal feature set you used earlier
        feature_cols = [
            "state",
            "district",
            "gwl",
            "et",
            "effective_recharge",
            "rainfall_7day_ma",
            "gwl_7day_ma",
            "gwl_change",
        ]

    if specific_yield is None:
        # derive from AquiferClassifier default mapping
        specific_yield = AquiferClassifier.get_specific_yield(aquifer_type)

    return {
        "model": model,
        "scaler": scaler,
        "feature_cols": feature_cols,
        "specific_yield": float(specific_yield),
    }


# ===========
# Recharge prediction logic
# ===========
def predict_recharge(state, district):
    # 1) fetch series
    gwl = fetch_gwl(district)
    rainfall = fetch_rainfall(district)
    et = fetch_et(district)

    if gwl.empty:
        raise HTTPException(400, f"No GWL data for district {district}")

    # 2) merge (nearest matching dates)
    merged = merge_nearest(gwl, rainfall, "rainfall")
    merged = merge_nearest(merged, et, "et")

    # 3) feature engineering (your function must return a DataFrame with columns expected by feature_cols)
    features_df = generate_all_features(merged)  # must exist and create derived features
    if features_df is None or features_df.empty:
        raise HTTPException(500, "Feature engineering returned no rows")

    # use last available row for prediction
    last = features_df.iloc[[-1]].copy()

    # 4) determine aquifer type
    aquifer_type = AquiferClassifier.classify(state, district)

    # 5) load model package for that aquifer
    model_pkg = load_model(aquifer_type)
    model = model_pkg["model"]
    scaler = model_pkg.get("scaler")
    feature_cols = model_pkg["feature_cols"]
    sy = model_pkg["specific_yield"]

    # 6) ensure required features present
    missing = [c for c in feature_cols if c not in last.columns]
    if missing:
        # helpful error: list missing columns
        raise HTTPException(
            400,
            f"Model expects features not present after engineering: {missing}",
        )

    # 7) prepare array & scale
    X = last[feature_cols].astype(float).values  # shape (1, n)
    if scaler is not None:
        try:
            X_scaled = scaler.transform(X)
        except Exception:
            # if scaler cannot transform, fall back to raw features but warn
            X_scaled = X
    else:
        X_scaled = X

    # 8) predict
    try:
        y_pred = model.predict(X_scaled, verbose=0) if hasattr(model, "predict") else model.predict(X_scaled)
        # convert to scalar
        if isinstance(y_pred, (list, tuple, np.ndarray)):
            y_val = float(np.array(y_pred).flatten()[0])
        else:
            y_val = float(y_pred)
    except Exception as e:
        raise HTTPException(500, f"Model prediction failed: {str(e)}")

    actual_gwl = float(last["gwl"].iloc[0])

    # compute recharge (WTF method). convert to mm/day:
    # R_mm_per_day = Sy * (Δh / Δt) * 1000 ; here Δt = 1 day, Δh = actual - predicted (m)
    delta_h = actual_gwl - y_val
    recharge_mm_per_day = sy * (delta_h / 1.0) * 1000.0
    recharge_mm_per_month = recharge_mm_per_day * 30.0

    return {
        "state": state,
        "district": district,
        "aquifer_type": aquifer_type,
        
        "actual_gwl_m": actual_gwl,
        "delta_h_m": delta_h,
        "specific_yield": sy,
        "recharge_mm_per_day": recharge_mm_per_day,
        "recharge_mm_per_month": recharge_mm_per_month,
        "used_feature_cols": feature_cols,
    }



# ===========
# Endpoints
# ===========
@app.post("/recharge")
def recharge_api(req: RechargeReq):
    try:
        out = predict_recharge(req.state, req.district)
        return {"status": "success", "data": out}
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(500, str(e))
    

# optional: endpoint to get latest groundwater station list
@app.get("/groundwater/all")
def groundwater_all_api():
    try:
        data = fetch_groundwater_map_data()
        return {"status": "success", "count": len(data), "data": data}
    except Exception as e:
        raise HTTPException(500, str(e))


# Helper used by /groundwater/all (kept near bottom)
def fetch_groundwater_map_data():
    sql = """
        SELECT DISTINCT ON (m.station_code)
            m.station_code,
            m.station_name,
            m.latitude,
            m.longitude,
            m.state,
            m.district,
            g.data_value,
            g.data_time,
            g.unit
        FROM station_metadata_gw m
        LEFT JOIN groundwater_latest g
        ON m.station_code = g.station_code
        ORDER BY m.station_code, g.data_time DESC;
    """
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    cur.close()
    conn.close()

    output = []
    for r in rows:
        output.append(
            {
                "station_code": r[0],
                "station_name": r[1],
                "latitude": float(r[2]) if r[2] else None,
                "longitude": float(r[3]) if r[3] else None,
                "state": r[4],
                "district": r[5],
                "data_value": float(r[6]) if r[6] else None,
                "data_time": r[7],
                "unit": r[8],
            }
        )
    return output

@app.post("/classify")
def classify_api(req: ClassifyReq):
    """
    Calls your classification ML model
    Returns the category for the given state + district
    """
    try:
        result = classify_location(req.state, req.district)
        return {"status": "success", "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/trend/sens-slope")
def trend_sens_slope(req: TrendRequest):
    result = generate_trend(req.state, req.district)

    if result is None:
        raise HTTPException(status_code=404, detail="No data available for requested location")

    image_url = "/static/trend_images/" + os.path.basename(result["image_path"])

    return {
        "state": req.state,
        "district": req.district,
        "image_url": image_url,
        "slope": result["slope"]
    }

@app.post("/alerts")
def alerts_endpoint(req: DistrictAlertsRequest):
    return generate_alerts_for_district(req.state, req.district)




# ===========
# Run server
# ===========
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("ml_server:app", port=5001, host="0.0.0.0", reload=True)
