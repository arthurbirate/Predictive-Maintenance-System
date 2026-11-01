# ============================================================
# RULE-BASED DASHBOARD INDICATORS
# ============================================================


import math

def calculate_indicators(machine):
    air = machine["air"]
    process = machine["process"]
    rpm = machine["rpm"]
    torque = machine["torque"]
    wear = machine["wear"]

    temperature_difference = process - air

    # Mechanical power: torque (Nm) * angular speed (rad/s).
    power_watts = torque * 2.0 * math.pi * rpm / 60.0

    # HDF: critical criteria follow the specified AI4I thresholds.
    if temperature_difference < 8.6 and rpm < 1380:
        hdf_status = "Critical"
    elif temperature_difference < 9.6 and rpm < 1480:
        hdf_status = "Watch"
    else:
        hdf_status = "Normal"

    # PWF: critical criteria follow the specified power thresholds.
    if power_watts < 3500 or power_watts > 9000:
        pwf_status = "Critical"
    elif power_watts < 4000 or power_watts > 8500:
        pwf_status = "Watch"
    else:
        pwf_status = "Normal"

    # TWF: dashboard warning thresholds; not an ML prediction.
    if wear >= 200:
        tool_wear_status = "Critical"
    elif wear >= 180:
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