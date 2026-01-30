import pickle
import numpy as np
import os
from sklearn.preprocessing import StandardScaler
from ml.classification_features import generate_classification_features

MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

MODEL_FILE = os.path.join(MODEL_DIR, "best_model.pkl")
SCALER_FILE = os.path.join(MODEL_DIR, "scaler_best.pkl")
LABEL_FILE = os.path.join(MODEL_DIR, "label_encoder_best.pkl")
FEATURE_COLS_FILE = os.path.join(MODEL_DIR, "feature_columns_best.pkl")

# Load artifacts
with open(MODEL_FILE, "rb") as f:
    MODEL = pickle.load(f)

with open(SCALER_FILE, "rb") as f:
    SCALER = pickle.load(f)

with open(LABEL_FILE, "rb") as f:
    LABEL_ENCODER = pickle.load(f)

with open(FEATURE_COLS_FILE, "rb") as f:
    FEATURE_COLS = pickle.load(f)  # ['gwl_avg','trend_slope','rainfall_avg','recharge_avg']

def classify_location(state, district):
    """Main function to classify district."""
    feats = generate_classification_features(state, district)

    # Convert feature dict → ordered array
    X = np.array([[feats[col] for col in FEATURE_COLS]])

    # Scale
    X_scaled = SCALER.transform(X)

    # Predict
    class_id = MODEL.predict(X_scaled)[0]

    # Decode using label encoder
    class_label = LABEL_ENCODER.inverse_transform([class_id])[0]

    return {
        "state": state,
        "district": district,
        "features_used": feats,
        "predicted_class": class_label
    }
