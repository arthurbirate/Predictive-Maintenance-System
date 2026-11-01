
import joblib
import pandas as pd
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = (
    PROJECT_ROOT
    / "Model_training"
    / "Random_forest"
    / "randomF_model_b.pkl"
)

model = joblib.load(MODEL_PATH)

THRESHOLD = 0.55

def predict_failure(machine):

    data = pd.DataFrame([{
        "Air temperature [K]": machine["air"],
        "Process temperature [K]": machine["process"],
        "Rotational speed [rpm]": machine["rpm"],
        "Torque [Nm]": machine["torque"],
        "Tool wear [min]": machine["wear"]
    }])

    probability = model.predict_proba(data)[0][1]

    return {
        "failure_probability": round(float(probability), 4)
    }
