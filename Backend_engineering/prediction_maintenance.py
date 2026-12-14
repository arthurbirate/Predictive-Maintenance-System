"""
MachWatch AI - Calibrated CatBoost Predictive Maintenance

Generates machine failure probabilities using a calibrated
CatBoost model and seven sensor-based input features.

The AI prediction is independent of engineering condition
indicators such as HDF, PWF and TWF.
"""

from pathlib import Path
import math
import joblib
import pandas as pd


# =========================================================
# 1. MODEL CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = (
    PROJECT_ROOT
    / "Model_training"
    / "catboost_model"
    / "catboost_model_final.pkl"
)

FAILURE_THRESHOLD = 0.40
HIGH_RISK_THRESHOLD = 0.70

FEATURE_COLUMNS = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "Temperature difference [K]",
    "Power [W]",
]

MACHINE_KEYS = (
    "air",
    "process",
    "rpm",
    "torque",
    "wear",
)


# =========================================================
# 2. LOAD CALIBRATED CATBOOST MODEL
# =========================================================

def _load_model():
    """Load and validate the saved calibrated model."""

    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"CatBoost model was not found at: {MODEL_PATH}"
        )

    artifact = joblib.load(MODEL_PATH)

    # Support the model dictionary saved during training.
    if isinstance(artifact, dict):

        if "model" not in artifact:
            raise KeyError(
                "Saved model dictionary does not contain 'model'."
            )

        loaded_model = artifact["model"]

        saved_threshold = float(
            artifact.get("threshold", FAILURE_THRESHOLD)
        )

        feature_columns = list(
            artifact.get("feature_columns", FEATURE_COLUMNS)
        )

    else:
        # Support models saved directly using joblib.
        loaded_model = artifact
        saved_threshold = FAILURE_THRESHOLD

        feature_columns = list(
            getattr(
                loaded_model,
                "feature_names_in_",
                getattr(
                    loaded_model,
                    "feature_names_",
                    FEATURE_COLUMNS
                )
            )
        )

    if not hasattr(loaded_model, "predict_proba"):
        raise TypeError(
            "The loaded model does not support predict_proba."
        )

    if not hasattr(loaded_model, "classes_"):
        raise TypeError(
            "The loaded model does not expose class labels."
        )

    if not 0.0 < saved_threshold < HIGH_RISK_THRESHOLD:
        raise ValueError(
            f"Invalid classification threshold: {saved_threshold}"
        )

    if not math.isclose(
        saved_threshold,
        FAILURE_THRESHOLD,
        abs_tol=1e-8
    ):
        raise ValueError(
            f"Saved threshold {saved_threshold} does not match "
            f"configured threshold {FAILURE_THRESHOLD}."
        )

    if (
        len(feature_columns) != len(FEATURE_COLUMNS)
        or set(feature_columns) != set(FEATURE_COLUMNS)
    ):
        raise ValueError(
            f"Unexpected model features: {feature_columns}. "
            f"Expected: {FEATURE_COLUMNS}"
        )

    return loaded_model, saved_threshold, feature_columns


# Load the model once when the module starts.
model, MODEL_THRESHOLD, MODEL_FEATURE_COLUMNS = _load_model()

MODEL_CLASSES = list(model.classes_)

if set(MODEL_CLASSES) != {0, 1}:
    raise ValueError(
        f"Expected binary classes 0 and 1, "
        f"but received: {MODEL_CLASSES}"
    )

FAILURE_CLASS_INDEX = MODEL_CLASSES.index(1)


# =========================================================
# 3. SENSOR VALIDATION
# =========================================================

def validate_machine_readings(machine):
    """Validate incoming machine sensor readings."""

    missing_keys = [
        key for key in MACHINE_KEYS
        if key not in machine
    ]

    if missing_keys:
        raise ValueError(
            f"Missing machine readings: {missing_keys}"
        )

    try:
        values = {
            key: float(machine[key])
            for key in MACHINE_KEYS
        }

    except (TypeError, ValueError) as error:
        raise ValueError(
            "Machine readings must contain numeric values."
        ) from error

    if not all(
        math.isfinite(value)
        for value in values.values()
    ):
        raise ValueError(
            "Machine readings must contain finite values."
        )

    if any(
        values[key] < 0
        for key in ("rpm", "torque", "wear")
    ):
        raise ValueError(
            "RPM, torque and tool wear cannot be negative."
        )

    if values["air"] <= 0 or values["process"] <= 0:
        raise ValueError(
            "Absolute temperatures in Kelvin must be positive."
        )

    return values


# =========================================================
# 4. FEATURE ENGINEERING
# =========================================================

def prepare_features(machine):
    """Prepare the seven features used during model training."""

    values = validate_machine_readings(machine)

    air = values["air"]
    process = values["process"]
    rpm = values["rpm"]
    torque = values["torque"]
    wear = values["wear"]

    # Temperature difference in Kelvin.
    temperature_difference = process - air

    # Mechanical power in watts.
    power_watts = torque * 2.0 * math.pi * rpm / 60.0

    features = {
        "Air temperature [K]": air,
        "Process temperature [K]": process,
        "Rotational speed [rpm]": rpm,
        "Torque [Nm]": torque,
        "Tool wear [min]": wear,
        "Temperature difference [K]": temperature_difference,
        "Power [W]": power_watts,
    }

    if not all(
        math.isfinite(value)
        for value in features.values()
    ):
        raise ValueError(
            "Calculated model features must be finite."
        )

    # Preserve the exact feature order used during training.
    return pd.DataFrame(
        [features],
        columns=MODEL_FEATURE_COLUMNS
    )


# =========================================================
# 5. PROBABILITY VALIDATION
# =========================================================

def validate_probability(probability):
    """Ensure the predicted probability is valid."""

    probability = float(probability)

    if not math.isfinite(probability):
        raise ValueError(
            "CatBoost returned a non-finite probability."
        )

    if not 0.0 <= probability <= 1.0:
        raise ValueError(
            f"Invalid failure probability: {probability}"
        )

    return probability


# =========================================================
# 6. AI RISK CLASSIFICATION
# =========================================================

def calculate_prediction_status(probability):
    """
    Classify the AI failure risk.

    Normal:    Probability below 40%.
    Warning:   Probability from 40% to below 70%.
    High Risk: Probability of 70% or above.

    Critical machine conditions are determined separately
    using engineering indicators.
    """

    probability = validate_probability(probability)

    if probability >= HIGH_RISK_THRESHOLD:
        return "High Risk"

    if probability >= MODEL_THRESHOLD:
        return "Warning"

    return "Normal"


# =========================================================
# 7. CATBOOST FAILURE PREDICTION
# =========================================================

def predict_failure(machine):
    """
    Generate a calibrated failure probability from the
    current machine sensor readings.

    Returns:
        failure_probability:
            Calibrated probability between 0 and 1.

        predicted_failure:
            True when probability reaches the 40% threshold.

        machine_status:
            AI-based risk status before the simulator
            combines it with engineering indicators.
    """

    # Prepare model inputs.
    features = prepare_features(machine)

    # Generate calibrated failure probability.
    probabilities = model.predict_proba(features)

    probability = validate_probability(
        probabilities[0][FAILURE_CLASS_INDEX]
    )

    # Classify using the original unrounded probability.
    predicted_failure = probability >= MODEL_THRESHOLD

    status = calculate_prediction_status(probability)

    # Preserve existing database field names.
    return {
        "failure_probability": probability,
        "predicted_failure": bool(predicted_failure),
        "machine_status": status,
    }