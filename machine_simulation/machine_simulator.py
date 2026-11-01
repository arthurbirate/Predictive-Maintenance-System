



"""
MachWatch AI - Synthetic Machine Monitoring Simulator

- Simulates six machines with dynamic operating conditions.
- Saves sensor readings and rule-based TWF, HDF and PWF indicators to Supabase.
- Keeps failure_probability hardcoded as a temporary dashboard placeholder.
- Does not implement OSF, RNF, a machine_failure label, or an ML model.

Expected database functions:
    from capstone.Superbase_Database.database import save_readings, get_latest_reading

Expected get_latest_reading(machine_id) fields:
    air_temperature, process_temperature, rpm, torque, tool_wear

Expected save_readings(readings):
    Accepts a list of dictionaries using the field names created below.
"""

import logging
import math
import os
import random
import time
from datetime import datetime, timezone
from capstone.Backend_engineering.prediction_maintenance import predict_failure
from capstone.Backend_engineering.indicators_calculation import calculate_indicators
from capstone.machine_simulation.machines import MACHINE_PROFILES
from dotenv import load_dotenv

from capstone.Superbase_Database.database import (
    get_latest_reading,
    save_readings,
)

load_dotenv()

# ============================================================
# CONFIGURATION
# ============================================================

INTERVAL = 3.0  # Real-time seconds between database writes
SIMULATION_SPEED = float(os.getenv("SIMULATION_SPEED", "20"))

if SIMULATION_SPEED <= 0:
    raise ValueError("SIMULATION_SPEED must be greater than zero")

# # Temporary dashboard placeholder. This is NOT an ML prediction.
# FAILURE_PROBABILITY = 0.08

# A replacement occurs at a randomly selected wear value in this range.
TOOL_REPLACEMENT_MIN = 200.0
TOOL_REPLACEMENT_MAX = 240.0

# Limit elapsed time after pauses so the simulation does not jump too far.
MAX_ELAPSED_SECONDS = 10.0

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("machwatch-simulator")


# ============================================================
# MACHINE PROFILES
# ============================================================




# ============================================================
# GENERAL HELPERS
# ============================================================

def clamp(value, minimum, maximum):
    """Keep a numeric value inside the supplied inclusive range."""
    return max(minimum, min(float(value), maximum))


def choose_replacement_wear(current_wear):
    """
    Choose a replacement point between 200 and 240 operating minutes.

    If a machine is restored from the database, choose a threshold that
    is not lower than its already accumulated wear.
    """
    lower_bound = max(TOOL_REPLACEMENT_MIN, float(current_wear))
    return random.uniform(lower_bound, TOOL_REPLACEMENT_MAX)


# ============================================================
# INITIALIZE MACHINE STATES
# ============================================================

def initialize_machines():
    machines = {}

    for machine_id, profile in MACHINE_PROFILES.items():
        machine = {
            **profile,
            "target_load": profile["load"],
            "load_change_timer": random.uniform(20, 120),
            "ambient_offset": random.uniform(-0.3, 0.3),
            "ambient_change_timer": random.uniform(60, 180),
            "disturbance": 0.0,
            "disturbance_timer": 0.0,
            "next_disturbance_timer": random.uniform(60, 300),
        }

        try:
            latest = get_latest_reading(machine_id)
        except Exception:
            logger.exception(
                "%s: could not restore latest database reading; "
                "using initial profile",
                machine_id,
            )
            latest = None

        if latest:
            # Restore the most recent sensor state.
            machine["air"] = float(latest["air_temperature"])
            machine["process"] = float(latest["process_temperature"])
            machine["rpm"] = float(latest["rpm"])
            machine["torque"] = float(latest["torque"])
            machine["wear"] = float(latest["tool_wear"])

            # Estimate load from torque and the machine profile.
            machine["load"] = clamp(
                (machine["torque"] - profile["torque_base"])
                / profile["torque_load_effect"],
                0.0,
                1.0,
            )
            machine["target_load"] = machine["load"]
            logger.info("%s: restored latest readings", machine_id)
        else:
            logger.info("%s: using initial conditions", machine_id)

        machine["tool_replacement_wear"] = choose_replacement_wear(
            machine["wear"]
        )
        machines[machine_id] = machine

    return machines


# ============================================================
# WORKLOAD AND ENVIRONMENT
# ============================================================

def update_operating_conditions(machine, step):
    # Workload target changes at unpredictable intervals.
    machine["load_change_timer"] -= step

    if machine["load_change_timer"] <= 0:
        operating_mode = random.choices(
            ["normal", "light", "heavy"],
            weights=[65, 15, 20],
            k=1,
        )[0]

        if operating_mode == "light":
            machine["target_load"] = random.uniform(0.05, 0.30)
        elif operating_mode == "heavy":
            machine["target_load"] = random.uniform(0.75, 1.0)
        else:
            machine["target_load"] = random.uniform(0.25, 0.75)

        machine["load_change_timer"] = random.uniform(30, 180)

    # Environmental temperature drifts independently.
    machine["ambient_change_timer"] -= step

    if machine["ambient_change_timer"] <= 0:
        machine["ambient_offset"] = random.uniform(-1.2, 1.2)
        machine["ambient_change_timer"] = random.uniform(90, 300)

    # Occasional short-lived operating disturbances.
    machine["next_disturbance_timer"] -= step

    if (
        machine["next_disturbance_timer"] <= 0
        and machine["disturbance_timer"] <= 0
    ):
        machine["disturbance"] = random.choice([-1.0, -0.6, 0.6, 1.0])
        machine["disturbance_timer"] = random.uniform(15, 75)
        machine["next_disturbance_timer"] = random.uniform(120, 480)

    if machine["disturbance_timer"] > 0:
        machine["disturbance_timer"] -= step
        if machine["disturbance_timer"] <= 0:
            machine["disturbance"] = 0.0


# ============================================================
# TOOL REPLACEMENT
# ============================================================

def replace_tool_if_required(machine, machine_id):
    """Simulate maintenance when the machine reaches its wear limit."""
    if machine["wear"] >= machine["tool_replacement_wear"]:
        previous_wear = machine["wear"]
        machine["wear"] = 0.0
        machine["tool_replacement_wear"] = random.uniform(
            TOOL_REPLACEMENT_MIN,
            TOOL_REPLACEMENT_MAX,
        )
        logger.info(
            "%s: tool replaced at %.2f min; next replacement threshold %.2f min",
            machine_id,
            previous_wear,
            machine["tool_replacement_wear"],
        )


# ============================================================
# SIMULATE SENSOR CHANGES
# ============================================================

def update_machine(machine, simulated_seconds, machine_id):
    remaining = max(0.0, simulated_seconds)

    while remaining > 0:
        step = min(3.0, remaining)
        remaining -= step

        factor = step / 3.0
        noise_scale = math.sqrt(factor)

        update_operating_conditions(machine, step)

        # 1. Workload
        machine["load"] += (
            0.045 * factor * (machine["target_load"] - machine["load"])
            + random.gauss(0, 0.014) * noise_scale
        )
        machine["load"] = clamp(machine["load"], 0.0, 1.0)
        load = machine["load"]

        # 2. Air temperature
        ambient_target = machine["ambient"] + machine["ambient_offset"]
        machine["air"] += (
            0.018 * factor * (ambient_target - machine["air"])
            + random.gauss(0, 0.035) * noise_scale
        )
        machine["air"] = clamp(machine["air"], 295.0, 304.5)

        # 3. Rotational speed
        target_rpm = (
            machine["rpm_base"]
            - machine["rpm_load_effect"] * load
            - machine["disturbance"] * 55
        )
        machine["rpm"] += (
            0.18 * factor * (target_rpm - machine["rpm"])
            + random.gauss(0, 7.0) * noise_scale
        )
        machine["rpm"] = clamp(machine["rpm"], 1150.0, 1800.0)

        # 4. Torque
        target_torque = (
            machine["torque_base"]
            + machine["torque_load_effect"] * load
            + machine["disturbance"] * 3.0
        )
        machine["torque"] += (
            0.18 * factor * (target_torque - machine["torque"])
            + random.gauss(0, 0.7) * noise_scale
        )
        machine["torque"] = clamp(machine["torque"], 10.0, 75.0)

        # 5. Process temperature
        current_delta = machine["process"] - machine["air"]
        target_delta = (
            machine["delta_base"]
            - machine["delta_load_effect"] * load
            - machine["disturbance"] * 0.45
        )
        target_delta = clamp(target_delta, 7.0, 12.5)

        new_delta = (
            current_delta
            + machine["cooling_response"] * factor
            * (target_delta - current_delta)
            + random.gauss(0, 0.10) * noise_scale
        )
        new_delta = clamp(new_delta, 7.0, 12.5)
        machine["process"] = machine["air"] + new_delta

        # 6. Tool wear: one simulated operating minute per 60 seconds.
        machine["wear"] += step / 60.0
        replace_tool_if_required(machine, machine_id)



# ============================================================
# CREATE DATABASE READING
# ============================================================

def create_reading(machine_id, machine, timestamp):
    indicators = calculate_indicators(machine)
    prediction = predict_failure(machine)

    return {
        "machine_id": machine_id,
        "recorded_at": timestamp,
        "air_temperature": round(machine["air"], 2),
        "process_temperature": round(machine["process"], 2),
        "rpm": round(machine["rpm"], 2),
        "torque": round(machine["torque"], 2),
        "tool_wear": round(machine["wear"], 2),

        **prediction,
        **indicators
    }


# ============================================================
# MAIN SIMULATOR LOOP
# ============================================================


def run_simulator():
    machines = initialize_machines()

    logger.info("MachWatch AI simulator started")
    logger.info("Machines: %s", len(machines))
    logger.info("Database write interval: %.1f seconds", INTERVAL)
    logger.info("Simulation speed: %.1fx", SIMULATION_SPEED)
    logger.info("Failure probability source: Random Forest model")

    last_update = time.monotonic()

    try:
        while True:
            cycle_start = time.monotonic()
            elapsed = cycle_start - last_update
            last_update = cycle_start

            # Avoid a large simulation jump after a pause or debugger stop.
            elapsed = min(elapsed, MAX_ELAPSED_SECONDS)
            simulated_seconds = elapsed * SIMULATION_SPEED

            timestamp = datetime.now(timezone.utc).isoformat()
            readings = []

            for machine_id, machine in machines.items():
                update_machine(machine, simulated_seconds, machine_id)

                readings.append(
                    create_reading(machine_id, machine, timestamp)
                )

            try:
                save_readings(readings)
                logger.info("Saved %d machine readings", len(readings))

                for reading in readings:
                    logger.info(
                        "%s | Air %.1f K | Process %.1f K | "
                        "RPM %.0f | Torque %.1f Nm | Wear %.1f min | "
                        "HDF %s | PWF %s | TWF %s | Failure probability %.1f%%",
                        reading["machine_id"],
                        reading["air_temperature"],
                        reading["process_temperature"],
                        reading["rpm"],
                        reading["torque"],
                        reading["tool_wear"],
                        reading["hdf_status"],
                        reading["pwf_status"],
                        reading["tool_wear_status"],
                        reading["failure_probability"] * 100,
                    )

            except Exception:
                logger.exception("Database write failed")

            processing_time = time.monotonic() - cycle_start
            time.sleep(max(0.0, INTERVAL - processing_time))

    except KeyboardInterrupt:
        logger.info("Simulator stopped by user")


if __name__ == "__main__":
    run_simulator()
