
import time
import random
import math
from database import save_readings

machines = ["M01", "M02", "M03", "M04"]

while True:
    readings = []

    for machine_id in machines:
        air = round(random.uniform(298, 302), 2)
        process = round(air + random.uniform(9, 11), 2)
        rpm = round(random.uniform(1400, 1600), 2)
        torque = round(random.uniform(35, 50), 2)
        wear = round(random.uniform(50, 190), 2)

        temperature_difference = round(process - air, 2)
        power_watts = round(torque * 2 * math.pi * rpm / 60, 2)

        reading = {
            "machine_id": machine_id,
            "air_temperature": air,
            "process_temperature": process,
            "rpm": rpm,
            "torque": torque,
            "tool_wear": wear,
            "failure_probability": 0.08,  # Placeholder
            "hdf_status": "Normal",        # Placeholder
            "pwf_status": "Normal",        # Placeholder
            "tool_wear_status": "Normal",  # Placeholder
            "temperature_difference": temperature_difference,
            "power_watts": power_watts
        }

        readings.append(reading)

    try:
        save_readings(readings)
        print("Saved 4 machine readings to Supabase")
    except Exception as error:
        print("Database error:", error)

    time.sleep(3)
