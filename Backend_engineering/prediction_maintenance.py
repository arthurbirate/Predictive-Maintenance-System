"""Random Forest predictive-maintenance inference."""
from pathlib import Path
import math
import joblib
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = PROJECT_ROOT / "Model_training" / "Random_forest" / "randomF_model_b.pkl"
WARNING_THRESHOLD = 0.55
CRITICAL_THRESHOLD = 0.70
FEATURE_COLUMNS = [
    "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]",
]

def _load_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Random Forest model was not found at: {MODEL_PATH}")
    return joblib.load(MODEL_PATH)

model = _load_model()

def predict_failure(machine):
    """Return genuine model probability and compatible inference fields."""
    values = [float(machine[key]) for key in ("air", "process", "rpm", "torque", "wear")]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Model inputs must be finite")
    data = pd.DataFrame([values], columns=FEATURE_COLUMNS)
    classes = list(model.classes_)
    if 1 not in classes:
        raise ValueError(f"Failure class 1 not present in model classes: {classes}")
    probability = float(model.predict_proba(data)[0][classes.index(1)])
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError(f"Invalid model probability: {probability}")
    status = ("Critical" if probability >= CRITICAL_THRESHOLD else
              "Warning" if probability >= WARNING_THRESHOLD else "Normal")
    return {
        "failure_probability": round(probability, 4),
        "predicted_failure": bool(probability >= WARNING_THRESHOLD),
        # Retained for existing consumers; simulator applies hysteresis to final status.
        "machine_status": status,
    }
