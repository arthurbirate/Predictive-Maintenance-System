"""
MachWatch AI - Rule-Based Condition Monitoring

Evaluates three engineering indicators:
    HDF: Heat Dissipation Failure
    PWF: Power Failure
    TWF: Tool Wear Failure

HDF and PWF critical thresholds follow the documented
AI4I 2020 Predictive Maintenance Dataset rules.

Tool wear thresholds represent maintenance requirements,
rather than confirmation of an actual tool failure.

These demonstration thresholds must be validated before
use in real industrial equipment.
"""

import math


# =====================================================
# 1. ENGINEERING THRESHOLDS
# =====================================================

INDICATOR_LIMITS = {
    "hdf": {
        "critical_delta": 8.6,
        "critical_rpm": 1380.0,
        "watch_delta": 9.6,
        "watch_rpm": 1480.0,
    },

    "pwf": {
        "critical_min": 3500.0,
        "critical_max": 9000.0,
        "watch_min": 4000.0,
        "watch_max": 8500.0,
    },

    "twf": {
        "replacement_wear": 200.0,
        "watch_wear": 180.0,
    },
}


# =====================================================
# 2. SENSOR VALIDATION
# =====================================================

def validate_sensor_values(machine):
    """Validate and return the required sensor readings."""

    required = ("air", "process", "rpm", "torque", "wear")

    missing = [
        key for key in required
        if key not in machine
    ]

    if missing:
        raise KeyError(
            f"Missing machine sensor values: {missing}"
        )

    values = {
        key: float(machine[key])
        for key in required
    }

    if not all(
        math.isfinite(value)
        for value in values.values()
    ):
        raise ValueError(
            "Machine sensor values must be finite numbers."
        )

    if any(
        values[key] < 0
        for key in ("rpm", "torque", "wear")
    ):
        raise ValueError(
            "RPM, torque and tool wear cannot be negative."
        )

    return values


# =====================================================
# 3. ENGINEERED FEATURES
# =====================================================

def calculate_temperature_difference(air, process):
    """Calculate the process-to-air temperature difference."""

    return process - air


def calculate_power(rpm, torque):
    """Calculate mechanical power in watts."""

    return torque * 2.0 * math.pi * rpm / 60.0


# =====================================================
# 4. HEAT DISSIPATION INDICATOR (HDF)
# =====================================================

def calculate_hdf_status(temperature_difference, rpm):
    """Evaluate the machine's heat dissipation condition."""

    limits = INDICATOR_LIMITS["hdf"]

    if (
        temperature_difference < limits["critical_delta"]
        and rpm < limits["critical_rpm"]
    ):
        return "Critical"

    if (
        temperature_difference < limits["watch_delta"]
        and rpm < limits["watch_rpm"]
    ):
        return "Watch"

    return "Normal"


# =====================================================
# 5. POWER FAILURE INDICATOR (PWF)
# =====================================================

def calculate_pwf_status(power_watts):
    """Evaluate whether mechanical power is within limits."""

    limits = INDICATOR_LIMITS["pwf"]

    if (
        power_watts < limits["critical_min"]
        or power_watts > limits["critical_max"]
    ):
        return "Critical"

    if (
        power_watts < limits["watch_min"]
        or power_watts > limits["watch_max"]
    ):
        return "Watch"

    return "Normal"


# =====================================================
# 6. TOOL WEAR INDICATOR (TWF)
# =====================================================

def calculate_twf_status(wear):
    """Evaluate tool wear and replacement requirements."""

    limits = INDICATOR_LIMITS["twf"]

    if wear >= limits["replacement_wear"]:
        return "Replacement Due"

    if wear >= limits["watch_wear"]:
        return "Watch"

    return "Normal"


# =====================================================
# 7. MAIN INDICATOR CALCULATION
# =====================================================

def calculate_indicators(machine):
    """
    Calculate engineering indicators from machine readings.

    Returns:
        hdf_status: Heat dissipation condition.
        pwf_status: Mechanical power condition.
        tool_wear_status: Tool maintenance condition.
        temperature_difference: Temperature difference.
        power_watts: Calculated mechanical power.
    """

    # Validate incoming sensor readings
    values = validate_sensor_values(machine)

    air = values["air"]
    process = values["process"]
    rpm = values["rpm"]
    torque = values["torque"]
    wear = values["wear"]

    # Calculate engineered features
    temperature_difference = (
        calculate_temperature_difference(air, process)
    )

    power_watts = calculate_power(rpm, torque)

    # Evaluate engineering conditions
    hdf_status = calculate_hdf_status(
        temperature_difference,
        rpm
    )

    pwf_status = calculate_pwf_status(
        power_watts
    )

    tool_wear_status = calculate_twf_status(
        wear
    )

    # Return results using existing database field names
    return {
        "hdf_status": hdf_status,
        "pwf_status": pwf_status,
        "tool_wear_status": tool_wear_status,
        "temperature_difference": round(
            temperature_difference, 2
        ),
        "power_watts": round(power_watts, 2),
    }