# recharge_model.py

import pickle
import os
import numpy as np
import pandas as pd
from .aquifer_classifier import AquiferClassifier

MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")


def load_model_for_aquifer(aquifer_type):
    file = f"gw_recharge_{aquifer_type}.pkl"
    path = os.path.join(MODEL_DIR, file)

    if not os.path.exists(path):
        raise FileNotFoundError(f"Model file not found: {path}")

    with open(path, "rb") as f:
        package = pickle.load(f)

    return package   # contains model, scaler, feature_cols, specific_yield


def build_features(rainfall, et, gwl):
    """
    Minimal features required by your PKL models.
    Adjust only if your PKLs need more inputs.
    """
    df = pd.DataFrame([{
        "rainfall": float(rainfall),
        "et": float(et),
        "gwl": float(gwl),
        "effective_recharge": float(rainfall - et),
        "rainfall_7day_ma": float(rainfall),
        "gwl_7day_ma": float(gwl),
        "gwl_change": 0.0
    }])
    return df


def predict_recharge(state, district, rainfall, et, gwl):
    # 1. Determine aquifer type
    aquifer = AquiferClassifier.classify(state, district)

    # 2. Load PKL
    package = load_model_for_aquifer(aquifer)
    model = package["model"]
    scaler = package["scaler"]
    feature_cols = package["feature_cols"]
    Sy = package.get("specific_yield", 0.15)

    # 3. Build feature vector
    Xdf = build_features(rainfall, et, gwl)
    X = Xdf[feature_cols].values
    X_scaled = scaler.transform(X)

    # 4. Predict groundwater level rise
    pred_gwl = model.predict(X_scaled)[0][0]

    # 5. Recharge calculation
    delta_h = pred_gwl - gwl
    recharge_mm_day = Sy * delta_h * 1000

    return {
        "aquifer_type": aquifer,
        "predicted_gwl": float(pred_gwl),
        "specific_yield": Sy,
        "recharge_mm_day": float(recharge_mm_day)
    }

class RechargeModel:
    """
    Simple wrapper so our other files can call model.predict(...)
    """

    def predict(self, features):
        # features = { "gwl": value, "rainfall": ?, "et": ? }
        state = features.get("state")
        district = features.get("district")
        rainfall = features.get("rainfall", 0)
        et = features.get("et", 0)
        gwl = features["gwl"]

        result = predict_recharge(state, district, rainfall, et, gwl)
        return result["recharge_mm_day"]
