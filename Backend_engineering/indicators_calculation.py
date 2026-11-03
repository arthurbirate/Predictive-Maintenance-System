"""Rule-based HDF, PWF and TWF dashboard indicators.

Thresholds below are configurable demonstration limits. They are not universal
industrial safety limits and should be calibrated for the actual equipment.
"""

import math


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
        "critical_wear": 200.0,
        "watch_wear": 180.0,
    },
}


def calculate_indicators(machine):
    """Calculate dashboard indicator states from current sensor values.

    Returns HDF, PWF and TWF states, plus calculated temperature difference
    and mechanical power. Indicator states are independent of the ML model.
    """

    required = ("air", "process", "rpm", "torque", "wear")
    missing = [key for key in required if key not in machine]
    if missing:
        raise KeyError(f"Missing machine sensor values: {missing}")

    air = float(machine["air"])
    process = float(machine["process"])
    rpm = float(machine["rpm"])
    torque = float(machine["torque"])
    wear = float(machine["wear"])

    values = (air, process, rpm, torque, wear)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Machine sensor values must all be finite numbers")

    if rpm < 0 or torque < 0 or wear < 0:
        raise ValueError("RPM, torque and tool wear cannot be negative")

    temperature_difference = process - air

    # Mechanical power (W) = torque (Nm) * angular speed (rad/s).
    power_watts = torque * 2.0 * math.pi * rpm / 60.0

    limits = INDICATOR_LIMITS

    # HDF: heat-dissipation rule.
    if (
        temperature_difference < limits["hdf"]["critical_delta"]
        and rpm < limits["hdf"]["critical_rpm"]
    ):
        hdf_status = "Critical"
    elif (
        temperature_difference < limits["hdf"]["watch_delta"]
        and rpm < limits["hdf"]["watch_rpm"]
    ):
        hdf_status = "Watch"
    else:
        hdf_status = "Normal"

    # PWF: mechanical-power rule.
    if (
        power_watts < limits["pwf"]["critical_min"]
        or power_watts > limits["pwf"]["critical_max"]
    ):
        pwf_status = "Critical"
    elif (
        power_watts < limits["pwf"]["watch_min"]
        or power_watts > limits["pwf"]["watch_max"]
    ):
        pwf_status = "Watch"
    else:
        pwf_status = "Normal"

    # TWF: tool-wear rule.
    if wear >= limits["twf"]["critical_wear"]:
        tool_wear_status = "Critical"
    elif wear >= limits["twf"]["watch_wear"]:
        tool_wear_status = "Watch"
    else:
        tool_wear_status = "Normal"

    return {
        "hdf_status": hdf_status,
        "pwf_status": pwf_status,
        "tool_wear_status": tool_wear_status,
        "temperature_difference": round(temperature_difference, 2),
        "power_watts": round(power_watts, 2),
    }
