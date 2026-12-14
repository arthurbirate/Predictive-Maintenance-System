from fastapi import FastAPI
import numpy as np

from pydantic import BaseModel, Field, ConfigDict

from pathlib import Path
import joblib


BASE_DIR = Path(__file__).resolve().parent.parent.parent

MODEL_PATH = (
    BASE_DIR
    / "Model_training"
    / "catboost_model"
    / "catboost_model_final.pkl"
)


with open (MODEL_PATH, "rb") as f:
    model = joblib.load(f)



app = FastAPI(
    title="Predictive Maintenance & Machine Failure Prediction API",
    description=(
        "An intelligent predictive maintenance platform powered by "
        "machine learning, designed to monitor equipment health, "
        "predict potential machine failures, assess operational risks, "
        "and support proactive maintenance decision-making."
    ),
    version="1.0.0" 
)



class SensorData(BaseModel):

    model_config = ConfigDict(populate_by_name=True)

    air_temperature: float = Field(alias="Air temperature [K]")
    process_temperature: float = Field(alias="Process temperature [K]")
    rotational_speed: float = Field(alias="Rotational speed [rpm]")
    torque: float = Field(alias="Torque [Nm]")
    tool_wear: float = Field(alias="Tool wear [min]")



@app.get("/")
def home():
    return {"message": "Welcome to the Predictive Maintenance & Machine Failure Prediction API!"}


@app.post("/predict")
def predict_failure(data: SensorData):
    input_data = np.array([[data.air_temperature, data.process_temperature, data.rotational_speed, data.torque, data.tool_wear]])

  # Predict probabilities
    probabilities = model.predict_proba(input_data)[0]

    prediction = int(model.predict(input_data).item())

    no_failure_probability = float(probabilities[0])
    failure_probability = float(probabilities[1])

    response = {
        "prediction": prediction,
        "status": (
            "Machine Failure" if prediction == 1
            else "No Failure"
        ),
        "probabilities": {
            "no_failure": no_failure_probability,
            "machine_failure": failure_probability
        }
    }

    return response