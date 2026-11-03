
# """
# MachWatch AI - Dynamic Machine Simulator

# Automatic presentation simulation for M01, M02, M03 and M04.

# Features:
# - All four machines change operating conditions automatically.
# - Each machine has a different operating-cycle phase.
# - Air temperature, process temperature, RPM and torque evolve.
# - Tool wear increases naturally according to operating conditions.
# - M02 tool wear is logged with four decimal places.
# - Random Forest controls overall machine status.
# - HDF, PWF and TWF remain separate diagnostic indicators.
# - ML probabilities and failure statuses are never artificially forced.
# - Readings are saved to Supabase.
# - Warning/Critical hysteresis prevents rapid status switching.

# Run from the folder containing the capstone package:

#     python -m capstone.machine_simulation.machine_simulator
# """

# import os
# import math
# import time
# import random
# import logging

# from datetime import datetime, timezone

# from dotenv import load_dotenv


# # ============================================================
# # LOAD ENVIRONMENT
# # ============================================================

# load_dotenv()


# # ============================================================
# # PROJECT IMPORTS
# # ============================================================

# from capstone.Backend_engineering.prediction_maintenance import (
#     predict_failure,
# )

# from capstone.Backend_engineering.indicators_calculation import (
#     calculate_indicators,
# )

# from capstone.machine_simulation.machines import (
#     MACHINE_PROFILES,
# )

# from capstone.Superbase_Database.database import (
#     get_latest_reading,
#     save_readings,
# )


# # ============================================================
# # CONFIGURATION
# # ============================================================

# INTERVAL = 3.0

# SIMULATION_SPEED = float(
#     os.getenv("SIMULATION_SPEED", "10")
# )

# PRESENTATION_MODE = (
#     os.getenv("PRESENTATION_MODE", "true")
#     .strip()
#     .lower()
#     in {"1", "true", "yes", "on"}
# )

# DEMO_MODE = (
#     os.getenv("DEMO_MODE", "true")
#     .strip()
#     .lower()
#     in {"1", "true", "yes", "on"}
# )

# AUTO_TOOL_REPLACEMENT = (
#     os.getenv("AUTO_TOOL_REPLACEMENT", "false")
#     .strip()
#     .lower()
#     in {"1", "true", "yes", "on"}
# )

# PRESENTATION_CYCLE_SECONDS = float(
#     os.getenv("PRESENTATION_CYCLE_SECONDS", "240")
# )

# MAX_ELAPSED_SECONDS = 10.0

# TOOL_REPLACEMENT_MIN = 200.0
# TOOL_REPLACEMENT_MAX = 240.0


# if SIMULATION_SPEED <= 0:
#     raise ValueError(
#         "SIMULATION_SPEED must be greater than zero"
#     )

# if PRESENTATION_CYCLE_SECONDS <= 0:
#     raise ValueError(
#         "PRESENTATION_CYCLE_SECONDS must be positive"
#     )


# # ============================================================
# # ML STATUS THRESHOLDS
# # ============================================================

# WARNING_ENTER_THRESHOLD = 0.55
# WARNING_EXIT_THRESHOLD = 0.50

# CRITICAL_ENTER_THRESHOLD = 0.70
# CRITICAL_EXIT_THRESHOLD = 0.65

# RECOVERY_REQUIRED_READINGS = 3


# # ============================================================
# # LOGGING
# # ============================================================

# logging.basicConfig(
#     level=os.getenv("LOG_LEVEL", "INFO").upper(),
#     format=(
#         "%(asctime)s | "
#         "%(levelname)s | "
#         "%(message)s"
#     ),
# )

# logger = logging.getLogger("machwatch-simulator")


# # ============================================================
# # PRESENTATION CONFIGURATION
# # ============================================================

# # Each machine operates at a different point in the cycle.
# # This prevents all machines from changing identically.

# MACHINE_PHASE_OFFSETS = {
#     "M01": 0.00,
#     "M02": 0.20,
#     "M03": 0.45,
#     "M04": 0.70,
# }

# # Operating-load ranges for each machine.
# # These are physical simulation inputs, not ML status values.

# MACHINE_LOAD_RANGES = {
#     "M01": (0.15, 0.90),
#     "M02": (0.25, 0.95),
#     "M03": (0.10, 0.95),
#     "M04": (0.15, 1.00),
# }


# # ============================================================
# # GENERAL HELPERS
# # ============================================================

# def clamp(value, minimum, maximum):
#     """Keep a value within its allowed range."""

#     return max(
#         minimum,
#         min(float(value), maximum),
#     )


# def choose_replacement_wear(current_wear):
#     """Select a future tool replacement threshold."""

#     current_wear = max(
#         0.0,
#         float(current_wear),
#     )

#     if current_wear >= TOOL_REPLACEMENT_MAX:
#         return current_wear

#     return random.uniform(
#         max(
#             TOOL_REPLACEMENT_MIN,
#             current_wear,
#         ),
#         TOOL_REPLACEMENT_MAX,
#     )


# # ============================================================
# # AUTOMATIC PRESENTATION WORKLOAD
# # ============================================================

# def get_presentation_load(machine_id, simulated_time):
#     """
#     Calculate a continuously changing workload.

#     Each machine follows a smooth operating cycle:
#         low load -> increasing load -> high load -> recovery

#     Phase offsets ensure machines behave independently.

#     This function never sets failure probability or status.
#     """

#     minimum, maximum = MACHINE_LOAD_RANGES.get(
#         machine_id,
#         (0.15, 0.95),
#     )

#     phase_offset = MACHINE_PHASE_OFFSETS.get(
#         machine_id,
#         0.0,
#     )

#     phase = (
#         simulated_time / PRESENTATION_CYCLE_SECONDS
#         + phase_offset
#     ) % 1.0

#     # Smooth cosine wave between 0 and 1.
#     cycle = (
#         1.0 - math.cos(2.0 * math.pi * phase)
#     ) / 2.0

#     target_load = (
#         minimum
#         + (maximum - minimum) * cycle
#     )

#     return clamp(
#         target_load,
#         0.0,
#         1.0,
#     )


# # ============================================================
# # MACHINE STATUS - RANDOM FOREST ONLY
# # ============================================================

# def update_machine_status(
#     probability,
#     indicators=None,
#     previous_status="Normal",
#     recovery_count=0,
# ):
#     """
#     Calculate overall machine status using only ML probability.

#     The indicators parameter is retained for compatibility,
#     but HDF/PWF/TWF do not influence machine status.

#     Hysteresis:
#         Normal -> Warning at 55%
#         Normal/Warning -> Critical at 70%
#         Critical -> Warning after 3 readings below 65%
#         Warning -> Normal after 3 readings below 50%
#     """

#     probability = float(probability)

#     if (
#         not math.isfinite(probability)
#         or not 0.0 <= probability <= 1.0
#     ):
#         raise ValueError(
#             f"Invalid failure probability: {probability}"
#         )

#     previous_status = str(
#         previous_status or "Normal"
#     ).strip().capitalize()

#     if previous_status not in {
#         "Normal",
#         "Warning",
#         "Critical",
#     }:
#         previous_status = "Normal"

#     try:
#         recovery_count = max(
#             0,
#             int(recovery_count),
#         )
#     except (TypeError, ValueError):
#         recovery_count = 0

#     # --------------------------------------------------------
#     # PREVIOUSLY CRITICAL
#     # --------------------------------------------------------

#     if previous_status == "Critical":

#         if probability < CRITICAL_EXIT_THRESHOLD:
#             recovery_count += 1

#             if (
#                 recovery_count
#                 >= RECOVERY_REQUIRED_READINGS
#             ):
#                 return "Warning", 0

#         else:
#             recovery_count = 0

#         return "Critical", recovery_count

#     # --------------------------------------------------------
#     # PREVIOUSLY WARNING
#     # --------------------------------------------------------

#     if previous_status == "Warning":

#         if probability >= CRITICAL_ENTER_THRESHOLD:
#             return "Critical", 0

#         if probability < WARNING_EXIT_THRESHOLD:
#             recovery_count += 1

#             if (
#                 recovery_count
#                 >= RECOVERY_REQUIRED_READINGS
#             ):
#                 return "Normal", 0

#         else:
#             recovery_count = 0

#         return "Warning", recovery_count

#     # --------------------------------------------------------
#     # PREVIOUSLY NORMAL
#     # --------------------------------------------------------

#     if probability >= CRITICAL_ENTER_THRESHOLD:
#         return "Critical", 0

#     if probability >= WARNING_ENTER_THRESHOLD:
#         return "Warning", 0

#     return "Normal", 0


# # ============================================================
# # INITIALIZE MACHINES
# # ============================================================

# def initialize_machines():
#     """
#     Initialize all machines.

#     DEMO_MODE=true:
#         Use starting profiles.

#     DEMO_MODE=false:
#         Restore latest sensor readings from Supabase.
#     """

#     machines = {}

#     for machine_id, profile in MACHINE_PROFILES.items():

#         machine = {
#             **profile,

#             "target_load": float(profile["load"]),

#             "load_change_timer": random.uniform(
#                 20.0,
#                 120.0,
#             ),

#             "ambient_offset": random.uniform(
#                 -0.3,
#                 0.3,
#             ),

#             "ambient_change_timer": random.uniform(
#                 60.0,
#                 180.0,
#             ),

#             "disturbance": 0.0,

#             "disturbance_timer": 0.0,

#             "next_disturbance_timer": random.uniform(
#                 60.0,
#                 300.0,
#             ),

#             "machine_status": "Normal",

#             "recovery_count": 0,
#         }

#         latest = None

#         if DEMO_MODE:

#             logger.info(
#                 "%s: starting from demonstration profile",
#                 machine_id,
#             )

#         else:

#             try:
#                 latest = get_latest_reading(
#                     machine_id
#                 )

#             except Exception:
#                 logger.exception(
#                     "%s: unable to restore database reading",
#                     machine_id,
#                 )

#         if latest:

#             machine["air"] = float(
#                 latest["air_temperature"]
#             )

#             machine["process"] = float(
#                 latest["process_temperature"]
#             )

#             machine["rpm"] = float(
#                 latest["rpm"]
#             )

#             machine["torque"] = float(
#                 latest["torque"]
#             )

#             machine["wear"] = float(
#                 latest["tool_wear"]
#             )

#             saved_status = str(
#                 latest.get("machine_status")
#                 or "Normal"
#             ).strip().capitalize()

#             if saved_status in {
#                 "Normal",
#                 "Warning",
#                 "Critical",
#             }:
#                 machine["machine_status"] = saved_status

#             machine["load"] = clamp(
#                 (
#                     machine["torque"]
#                     - profile["torque_base"]
#                 )
#                 / max(
#                     profile["torque_load_effect"],
#                     0.0001,
#                 ),
#                 0.0,
#                 1.0,
#             )

#             machine["target_load"] = machine["load"]

#             logger.info(
#                 "%s: restored saved readings",
#                 machine_id,
#             )

#         machine["tool_replacement_wear"] = (
#             choose_replacement_wear(
#                 machine["wear"]
#             )
#         )

#         machines[machine_id] = machine

#     return machines


# # ============================================================
# # OPERATING CONDITIONS
# # ============================================================

# def update_operating_conditions(
#     machine,
#     step,
#     machine_id,
#     simulated_time,
# ):
#     """
#     Update workload, ambient conditions and disturbances.

#     In presentation mode:
#         Workload follows the automatic cycle.

#     In normal mode:
#         Workload changes randomly over time.
#     """

#     # --------------------------------------------------------
#     # WORKLOAD
#     # --------------------------------------------------------

#     if PRESENTATION_MODE:

#         machine["target_load"] = (
#             get_presentation_load(
#                 machine_id,
#                 simulated_time,
#             )
#         )

#     else:

#         machine["load_change_timer"] -= step

#         if machine["load_change_timer"] <= 0:

#             operating_mode = random.choices(
#                 ["normal", "light", "heavy"],
#                 weights=[65, 15, 20],
#                 k=1,
#             )[0]

#             if operating_mode == "light":

#                 machine["target_load"] = (
#                     random.uniform(
#                         0.05,
#                         0.30,
#                     )
#                 )

#             elif operating_mode == "heavy":

#                 machine["target_load"] = (
#                     random.uniform(
#                         0.75,
#                         1.00,
#                     )
#                 )

#             else:

#                 machine["target_load"] = (
#                     random.uniform(
#                         0.25,
#                         0.75,
#                     )
#                 )

#             machine["load_change_timer"] = (
#                 random.uniform(
#                     30.0,
#                     180.0,
#                 )
#             )

#     # --------------------------------------------------------
#     # AMBIENT TEMPERATURE VARIATION
#     # --------------------------------------------------------

#     machine["ambient_change_timer"] -= step

#     if machine["ambient_change_timer"] <= 0:

#         machine["ambient_offset"] = (
#             random.uniform(
#                 -1.2,
#                 1.2,
#             )
#         )

#         machine["ambient_change_timer"] = (
#             random.uniform(
#                 90.0,
#                 300.0,
#             )
#         )

#     # --------------------------------------------------------
#     # OPERATING DISTURBANCES
#     # --------------------------------------------------------

#     machine["next_disturbance_timer"] -= step

#     if (
#         machine["next_disturbance_timer"] <= 0
#         and machine["disturbance_timer"] <= 0
#     ):

#         machine["disturbance"] = random.choice(
#             [-1.0, -0.6, 0.6, 1.0]
#         )

#         machine["disturbance_timer"] = (
#             random.uniform(
#                 15.0,
#                 75.0,
#             )
#         )

#         machine["next_disturbance_timer"] = (
#             random.uniform(
#                 120.0,
#                 480.0,
#             )
#         )

#     if machine["disturbance_timer"] > 0:

#         machine["disturbance_timer"] -= step

#         if machine["disturbance_timer"] <= 0:
#             machine["disturbance"] = 0.0


# # ============================================================
# # TOOL WEAR CALCULATION
# # ============================================================

# def calculate_tool_wear_increment(machine, step):
#     """
#     Calculate tool wear based on simulated operating time,
#     workload and thermal stress.

#     No artificial failure probabilities are introduced.
#     """

#     load = clamp(
#         machine["load"],
#         0.0,
#         1.0,
#     )

#     temperature_difference = (
#         machine["process"]
#         - machine["air"]
#     )

#     thermal_stress = clamp(
#         (temperature_difference - 10.0) / 2.5,
#         0.0,
#         1.0,
#     )

#     wear_multiplier = (
#         0.25
#         + 1.5 * (load ** 1.5)
#         + 0.25 * thermal_stress
#     )

#     wear_increment = (
#         step / 60.0
#     ) * wear_multiplier

#     return wear_increment * float(machine.get("wear_rate", 1.0))


# # ============================================================
# # TOOL REPLACEMENT
# # ============================================================

# def replace_tool_if_required(
#     machine,
#     machine_id,
# ):
#     """
#     Replace a tool only when automatic maintenance is enabled.
#     """

#     if (
#         machine["wear"]
#         >= machine["tool_replacement_wear"]
#     ):

#         previous_wear = machine["wear"]

#         machine["wear"] = 0.0

#         machine["tool_replacement_wear"] = (
#             random.uniform(
#                 TOOL_REPLACEMENT_MIN,
#                 TOOL_REPLACEMENT_MAX,
#             )
#         )

#         logger.info(
#             "%s: tool replaced at %.4f min",
#             machine_id,
#             previous_wear,
#         )


# # ============================================================
# # UPDATE MACHINE SENSORS
# # ============================================================

# def update_machine(
#     machine,
#     simulated_seconds,
#     machine_id,
#     simulated_time=0.0,
# ):
#     """
#     Update all machine sensors.

#     Uses short integration steps to keep changes smooth
#     even when SIMULATION_SPEED is high.
#     """

#     remaining = max(
#         0.0,
#         float(simulated_seconds),
#     )

#     current_time = (
#         simulated_time - remaining
#     )

#     while remaining > 0:

#         step = min(
#             3.0,
#             remaining,
#         )

#         remaining -= step
#         current_time += step

#         factor = step / 3.0

#         noise_scale = math.sqrt(
#             factor
#         )

#         # ----------------------------------------------------
#         # 1. OPERATING CONDITIONS
#         # ----------------------------------------------------

#         update_operating_conditions(
#             machine,
#             step,
#             machine_id,
#             current_time,
#         )

#         # ----------------------------------------------------
#         # 2. WORKLOAD
#         # ----------------------------------------------------

#         machine["load"] += (
#             (1.0 - math.exp(-step / 25.0))
#             * (
#                 machine["target_load"]
#                 - machine["load"]
#             )
#             + random.gauss(
#                 0.0,
#                 float(machine.get("load_volatility", 0.014)),
#             ) * noise_scale
#         )

#         machine["load"] = clamp(
#             machine["load"],
#             0.0,
#             1.0,
#         )

#         load = machine["load"]

#         # ----------------------------------------------------
#         # 3. AIR TEMPERATURE
#         # ----------------------------------------------------

#         ambient_target = (
#             machine["ambient"]
#             + machine["ambient_offset"]
#         )

#         machine["air"] += (
#             0.018
#             * factor
#             * (
#                 ambient_target
#                 - machine["air"]
#             )
#             + random.gauss(
#                 0.0,
#                 0.035,
#             ) * noise_scale
#         )

#         machine["air"] = clamp(
#             machine["air"],
#             295.0,
#             304.5,
#         )

#         # ----------------------------------------------------
#         # 4. ROTATIONAL SPEED
#         # ----------------------------------------------------

#         wear_excess = max(0.0, machine["wear"] - 100.0)

#         target_rpm = (
#             machine["rpm_base"]
#             - machine["rpm_load_effect"] * load
#             - machine["disturbance"] * 55.0
#             - 0.025 * wear_excess
#         )

#         machine["rpm"] += (
#             0.18
#             * factor
#             * (
#                 target_rpm
#                 - machine["rpm"]
#             )
#             + random.gauss(
#                 0.0,
#                 7.0,
#             ) * noise_scale
#         )

#         machine["rpm"] = clamp(
#             machine["rpm"],
#             1150.0,
#             1800.0,
#         )

#         # ----------------------------------------------------
#         # 5. TORQUE
#         # ----------------------------------------------------

#         target_torque = (
#             machine["torque_base"]
#             + machine["torque_load_effect"] * load
#             + machine["disturbance"] * 3.0
#             + machine.get("wear_torque_effect", 0.0) * wear_excess
#         )

#         machine["torque"] += (
#             0.18
#             * factor
#             * (
#                 target_torque
#                 - machine["torque"]
#             )
#             + random.gauss(
#                 0.0,
#                 0.7,
#             ) * noise_scale
#         )

#         machine["torque"] = clamp(
#             machine["torque"],
#             10.0,
#             75.0,
#         )

#         # ----------------------------------------------------
#         # 6. PROCESS TEMPERATURE
#         # ----------------------------------------------------

#         current_delta = (
#             machine["process"]
#             - machine["air"]
#         )

#         target_delta = (
#             machine["delta_base"]
#             - machine["delta_load_effect"] * load
#             - machine["disturbance"] * 0.45
#             + machine.get("wear_heat_effect", 0.0) * wear_excess
#         )

#         target_delta = clamp(
#             target_delta,
#             7.0,
#             12.5,
#         )

#         new_delta = (
#             current_delta
#             + machine["cooling_response"]
#             * factor
#             * (
#                 target_delta
#                 - current_delta
#             )
#             + random.gauss(
#                 0.0,
#                 0.10,
#             ) * noise_scale
#         )

#         new_delta = clamp(
#             new_delta,
#             7.0,
#             12.5,
#         )

#         machine["process"] = (
#             machine["air"]
#             + new_delta
#         )

#         # ----------------------------------------------------
#         # 7. TOOL WEAR
#         # ----------------------------------------------------

#         wear_increment = (
#             calculate_tool_wear_increment(
#                 machine,
#                 step,
#             )
#         )

#         machine["wear"] += wear_increment

#         # Never cap tool wear at 195 minutes.

#         if machine_id == "M02":

#             logger.debug(
#                 "M02 wear increment: %.6f | "
#                 "Accumulated wear: %.6f",
#                 wear_increment,
#                 machine["wear"],
#             )

#         # ----------------------------------------------------
#         # 8. OPTIONAL TOOL REPLACEMENT
#         # ----------------------------------------------------

#         if AUTO_TOOL_REPLACEMENT:

#             replace_tool_if_required(
#                 machine,
#                 machine_id,
#             )


# # ============================================================
# # CREATE SUPABASE READING
# # ============================================================

# def create_reading(
#     machine_id,
#     machine,
#     timestamp,
# ):
#     """
#     Generate one machine reading.

#     ML:
#         Determines overall machine status.

#     HDF/PWF/TWF:
#         Remain independent diagnostic indicators.
#     """

#     # --------------------------------------------------------
#     # RULE-BASED INDICATORS
#     # --------------------------------------------------------

#     indicators = calculate_indicators(
#         machine
#     )



#     print(
#          f"[HDF DEBUG] {machine_id} | "
#          f"Load: {machine['load']:.2f} | "
#          f"Delta: {machine['process'] - machine['air']:.2f} K | "
#          f"RPM: {machine['rpm']:.1f} | "
#          f"HDF: {indicators['hdf_status']}",
#          flush=True,
#      )
#     # --------------------------------------------------------
#     # RANDOM FOREST PREDICTION
#     # --------------------------------------------------------

#     prediction = predict_failure(
#         machine
#     )

#     if not isinstance(indicators, dict):
#         raise TypeError(
#             "calculate_indicators must return a dictionary"
#         )

#     if not isinstance(prediction, dict):
#         raise TypeError(
#             "predict_failure must return a dictionary"
#         )

#     probability = float(
#         prediction["failure_probability"]
#     )

#     if (
#         not math.isfinite(probability)
#         or not 0.0 <= probability <= 1.0
#     ):
#         raise ValueError(
#             f"Invalid ML probability: {probability}"
#         )

#     # --------------------------------------------------------
#     # UPDATE OVERALL ML STATUS
#     # --------------------------------------------------------

#     previous_status = machine.get(
#         "machine_status",
#         "Normal",
#     )

#     status, recovery_count = update_machine_status(
#         probability=probability,
#         previous_status=previous_status,
#         recovery_count=machine.get(
#             "recovery_count",
#             0,
#         ),
#     )

#     machine["machine_status"] = status
#     machine["recovery_count"] = recovery_count

#     # --------------------------------------------------------
#     # CHECK DATABASE FIELD CONFLICTS
#     # --------------------------------------------------------

#     overlap = (
#         set(prediction)
#         & set(indicators)
#     )

#     if overlap:
#         raise ValueError(
#             f"Duplicate prediction fields: {overlap}"
#         )

#     # --------------------------------------------------------
#     # BUILD DATABASE READING
#     # --------------------------------------------------------

#     reading = {
#         "machine_id": machine_id,

#         "recorded_at": timestamp,

#         "air_temperature": round(
#             machine["air"],
#             2,
#         ),

#         "process_temperature": round(
#             machine["process"],
#             2,
#         ),

#         "rpm": round(
#             machine["rpm"],
#             2,
#         ),

#         "torque": round(
#             machine["torque"],
#             2,
#         ),

#         # Four decimals make small wear changes visible.
#         "tool_wear": round(
#             machine["wear"],
#             4,
#         ),

#         # Original Random Forest outputs.
#         **prediction,

#         # Final status with hysteresis.
#         "machine_status": status,

#         # Independent diagnostic indicators.
#         **indicators,

    

    
#     }

#     return reading


# # ============================================================
# # MAIN SIMULATOR LOOP
# # ============================================================

# def run_simulator():
#     """
#     Run the continuous MachWatch AI simulation.
#     """

#     machines = initialize_machines()

#     simulated_time = 0.0

#     logger.info(
#         "MachWatch AI dynamic simulator started"
#     )

#     logger.info(
#         "Presentation mode: %s",
#         PRESENTATION_MODE,
#     )

#     logger.info(
#         "Demo mode: %s",
#         DEMO_MODE,
#     )

#     logger.info(
#         "Simulation speed: %.1fx",
#         SIMULATION_SPEED,
#     )

#     logger.info(
#         "Presentation cycle: %.1f simulated seconds",
#         PRESENTATION_CYCLE_SECONDS,
#     )

#     logger.info(
#         "Number of machines: %d",
#         len(machines),
#     )

#     logger.info(
#         "Database interval: %.1f seconds",
#         INTERVAL,
#     )

#     logger.info(
#         "Auto tool replacement: %s",
#         AUTO_TOOL_REPLACEMENT,
#     )

#     last_update = time.monotonic()

#     try:

#         while True:

#             cycle_start = time.monotonic()

#             elapsed = (
#                 cycle_start - last_update
#             )

#             last_update = cycle_start

#             elapsed = clamp(
#                 elapsed,
#                 0.0,
#                 MAX_ELAPSED_SECONDS,
#             )

#             simulated_seconds = (
#                 elapsed * SIMULATION_SPEED
#             )

#             simulated_time += simulated_seconds

#             timestamp = (
#                 datetime.now(timezone.utc)
#                 .isoformat()
#             )

#             readings = []

#             # ------------------------------------------------
#             # UPDATE ALL FOUR MACHINES
#             # ------------------------------------------------

#             for machine_id, machine in machines.items():

#                 update_machine(
#                     machine=machine,
#                     simulated_seconds=simulated_seconds,
#                     machine_id=machine_id,
#                     simulated_time=simulated_time,
#                 )

#                 reading = create_reading(
#                     machine_id=machine_id,
#                     machine=machine,
#                     timestamp=timestamp,
#                 )

#                 readings.append(reading)

#             # ------------------------------------------------
#             # SAVE TO SUPABASE
#             # ------------------------------------------------

#             try:

#                 save_readings(
#                     readings
#                 )

#                 logger.info(
#                     "Saved %d machine readings",
#                     len(readings),
#                 )

#                 # --------------------------------------------
#                 # LIVE MACHINE LOGGING
#                 # --------------------------------------------

#                 for reading in readings:

#                     logger.info(
#                         "%s | "
#                         "Air %.2f K | "
#                         "Process %.2f K | "
#                         "RPM %.1f | "
#                         "Torque %.2f Nm | "
#                         "Wear %.4f min | "
#                         "ML %.2f%% | "
#                         "Status %s | "
#                         "HDF %s | "
#                         "PWF %s | "
#                         "TWF %s",
#                         reading["machine_id"],
#                         reading["air_temperature"],
#                         reading["process_temperature"],
#                         reading["rpm"],
#                         reading["torque"],
#                         reading["tool_wear"],
#                         reading["failure_probability"] * 100,
#                         reading["machine_status"],
#                         reading["hdf_status"],
#                         reading["pwf_status"],
#                         reading["tool_wear_status"],
#                     )

#             except Exception:

#                 logger.exception(
#                     "Supabase database write failed"
#                 )

#             # ------------------------------------------------
#             # MAINTAIN REFRESH INTERVAL
#             # ------------------------------------------------

#             processing_time = (
#                 time.monotonic()
#                 - cycle_start
#             )

#             sleep_time = max(
#                 0.0,
#                 INTERVAL - processing_time,
#             )

#             time.sleep(
#                 sleep_time
#             )

#     except KeyboardInterrupt:

#         logger.info(
#             "MachWatch AI simulator stopped"
#         )


# # ============================================================
# # ENTRY POINT
# # ============================================================

# if __name__ == "__main__":
#     run_simulator()





"""
MachWatch AI - Dynamic Machine Simulator

Automatic presentation simulation for M01, M02, M03 and M04.

Features:
- All four machines change operating conditions automatically.
- Each machine has a different operating-cycle phase.
- Air temperature, process temperature, RPM and torque evolve.
- Tool wear increases naturally according to operating conditions.
- M02 tool wear is logged with four decimal places.
- Random Forest controls overall machine status.
- HDF, PWF and TWF remain separate diagnostic indicators.
- ML probabilities and failure statuses are never artificially forced.
- Readings are saved to Supabase.
- Warning/Critical hysteresis prevents rapid status switching.

Run from the folder containing the capstone package:

    python -m capstone.machine_simulation.machine_simulator
"""

print("===== MACHWATCH FILE LOADED =====", __file__, flush=True)

import os
import math
import time
import random
import logging

from datetime import datetime, timezone

from dotenv import load_dotenv


# ============================================================
# LOAD ENVIRONMENT
# ============================================================

load_dotenv()


# ============================================================
# PROJECT IMPORTS
# ============================================================

from capstone.Backend_engineering.prediction_maintenance import (
    predict_failure,
)

from capstone.Backend_engineering.indicators_calculation import (
    calculate_indicators,
)

from capstone.machine_simulation.machines import (
    MACHINE_PROFILES,
)

from capstone.Superbase_Database.database import (
    get_latest_reading,
    save_readings,
)


# ============================================================
# CONFIGURATION
# ============================================================

INTERVAL = 3.0

SIMULATION_SPEED = float(
    os.getenv("SIMULATION_SPEED", "10")
)

PRESENTATION_MODE = (
    os.getenv("PRESENTATION_MODE", "true")
    .strip()
    .lower()
    in {"1", "true", "yes", "on"}
)

DEMO_MODE = (
    os.getenv("DEMO_MODE", "true")
    .strip()
    .lower()
    in {"1", "true", "yes", "on"}
)

AUTO_TOOL_REPLACEMENT = (
    os.getenv("AUTO_TOOL_REPLACEMENT", "false")
    .strip()
    .lower()
    in {"1", "true", "yes", "on"}
)

PRESENTATION_CYCLE_SECONDS = float(
    os.getenv("PRESENTATION_CYCLE_SECONDS", "240")
)

MAX_ELAPSED_SECONDS = 10.0

TOOL_REPLACEMENT_MIN = 200.0
TOOL_REPLACEMENT_MAX = 240.0


if SIMULATION_SPEED <= 0:
    raise ValueError(
        "SIMULATION_SPEED must be greater than zero"
    )

if PRESENTATION_CYCLE_SECONDS <= 0:
    raise ValueError(
        "PRESENTATION_CYCLE_SECONDS must be positive"
    )


# ============================================================
# ML STATUS THRESHOLDS
# ============================================================

WARNING_ENTER_THRESHOLD = 0.55
WARNING_EXIT_THRESHOLD = 0.50

CRITICAL_ENTER_THRESHOLD = 0.70
CRITICAL_EXIT_THRESHOLD = 0.65

RECOVERY_REQUIRED_READINGS = 3


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger("machwatch-simulator")


# ============================================================
# PRESENTATION CONFIGURATION
# ============================================================

# Each machine operates at a different point in the cycle.
# This prevents all machines from changing identically.

MACHINE_PHASE_OFFSETS = {
    "M01": 0.00,
    "M02": 0.20,
    "M03": 0.45,
    "M04": 0.70,
}

# Operating-load ranges for each machine.
# These are physical simulation inputs, not ML status values.

MACHINE_LOAD_RANGES = {
    "M01": (0.15, 0.90),
    "M02": (0.25, 0.95),
    "M03": (0.10, 0.95),
    "M04": (0.15, 1.00),
}


# ============================================================
# GENERAL HELPERS
# ============================================================

def clamp(value, minimum, maximum):
    """Keep a value within its allowed range."""

    return max(
        minimum,
        min(float(value), maximum),
    )


def choose_replacement_wear(current_wear):
    """Select a future tool replacement threshold."""

    current_wear = max(
        0.0,
        float(current_wear),
    )

    if current_wear >= TOOL_REPLACEMENT_MAX:
        return current_wear

    return random.uniform(
        max(
            TOOL_REPLACEMENT_MIN,
            current_wear,
        ),
        TOOL_REPLACEMENT_MAX,
    )


# ============================================================
# AUTOMATIC PRESENTATION WORKLOAD
# ============================================================

def get_presentation_load(machine_id, simulated_time):
    """
    Calculate a continuously changing workload.

    Each machine follows a smooth operating cycle:
        low load -> increasing load -> high load -> recovery

    Phase offsets ensure machines behave independently.

    This function never sets failure probability or status.
    """

    minimum, maximum = MACHINE_LOAD_RANGES.get(
        machine_id,
        (0.15, 0.95),
    )

    phase_offset = MACHINE_PHASE_OFFSETS.get(
        machine_id,
        0.0,
    )

    phase = (
        simulated_time / PRESENTATION_CYCLE_SECONDS
        + phase_offset
    ) % 1.0

    # Smooth cosine wave between 0 and 1.
    cycle = (
        1.0 - math.cos(2.0 * math.pi * phase)
    ) / 2.0

    target_load = (
        minimum
        + (maximum - minimum) * cycle
    )

    return clamp(
        target_load,
        0.0,
        1.0,
    )


# ============================================================
# MACHINE STATUS - RANDOM FOREST ONLY
# ============================================================

def update_machine_status(
    probability,
    indicators=None,
    previous_status="Normal",
    recovery_count=0,
):
    """
    Calculate overall machine status using only ML probability.

    The indicators parameter is retained for compatibility,
    but HDF/PWF/TWF do not influence machine status.

    Hysteresis:
        Normal -> Warning at 55%
        Normal/Warning -> Critical at 70%
        Critical -> Warning after 3 readings below 65%
        Warning -> Normal after 3 readings below 50%
    """

    probability = float(probability)

    if (
        not math.isfinite(probability)
        or not 0.0 <= probability <= 1.0
    ):
        raise ValueError(
            f"Invalid failure probability: {probability}"
        )

    previous_status = str(
        previous_status or "Normal"
    ).strip().capitalize()

    if previous_status not in {
        "Normal",
        "Warning",
        "Critical",
    }:
        previous_status = "Normal"

    try:
        recovery_count = max(
            0,
            int(recovery_count),
        )
    except (TypeError, ValueError):
        recovery_count = 0

    # --------------------------------------------------------
    # PREVIOUSLY CRITICAL
    # --------------------------------------------------------

    if previous_status == "Critical":

        if probability < CRITICAL_EXIT_THRESHOLD:
            recovery_count += 1

            if (
                recovery_count
                >= RECOVERY_REQUIRED_READINGS
            ):
                return "Warning", 0

        else:
            recovery_count = 0

        return "Critical", recovery_count

    # --------------------------------------------------------
    # PREVIOUSLY WARNING
    # --------------------------------------------------------

    if previous_status == "Warning":

        if probability >= CRITICAL_ENTER_THRESHOLD:
            return "Critical", 0

        if probability < WARNING_EXIT_THRESHOLD:
            recovery_count += 1

            if (
                recovery_count
                >= RECOVERY_REQUIRED_READINGS
            ):
                return "Normal", 0

        else:
            recovery_count = 0

        return "Warning", recovery_count

    # --------------------------------------------------------
    # PREVIOUSLY NORMAL
    # --------------------------------------------------------

    if probability >= CRITICAL_ENTER_THRESHOLD:
        return "Critical", 0

    if probability >= WARNING_ENTER_THRESHOLD:
        return "Warning", 0

    return "Normal", 0


# ============================================================
# INITIALIZE MACHINES
# ============================================================

def initialize_machines():
    """
    Initialize all machines.

    DEMO_MODE=true:
        Use starting profiles.

    DEMO_MODE=false:
        Restore latest sensor readings from Supabase.
    """

    machines = {}

    for machine_id, profile in MACHINE_PROFILES.items():

        machine = {
            **profile,

            "target_load": float(profile["load"]),

            "load_change_timer": random.uniform(
                20.0,
                120.0,
            ),

            "ambient_offset": random.uniform(
                -0.3,
                0.3,
            ),

            "ambient_change_timer": random.uniform(
                60.0,
                180.0,
            ),

            "disturbance": 0.0,

            "disturbance_timer": 0.0,

            "next_disturbance_timer": random.uniform(
                60.0,
                300.0,
            ),

            "machine_status": "Normal",

            "recovery_count": 0,
        }

        latest = None

        if DEMO_MODE:

            logger.info(
                "%s: starting from demonstration profile",
                machine_id,
            )

        else:

            try:
                latest = get_latest_reading(
                    machine_id
                )

            except Exception:
                logger.exception(
                    "%s: unable to restore database reading",
                    machine_id,
                )

        if latest:

            machine["air"] = float(
                latest["air_temperature"]
            )

            machine["process"] = float(
                latest["process_temperature"]
            )

            machine["rpm"] = float(
                latest["rpm"]
            )

            machine["torque"] = float(
                latest["torque"]
            )

            machine["wear"] = float(
                latest["tool_wear"]
            )

            saved_status = str(
                latest.get("machine_status")
                or "Normal"
            ).strip().capitalize()

            if saved_status in {
                "Normal",
                "Warning",
                "Critical",
            }:
                machine["machine_status"] = saved_status

            machine["load"] = clamp(
                (
                    machine["torque"]
                    - profile["torque_base"]
                )
                / max(
                    profile["torque_load_effect"],
                    0.0001,
                ),
                0.0,
                1.0,
            )

            machine["target_load"] = machine["load"]

            logger.info(
                "%s: restored saved readings",
                machine_id,
            )

        machine["tool_replacement_wear"] = (
            choose_replacement_wear(
                machine["wear"]
            )
        )

        machines[machine_id] = machine

    return machines


# ============================================================
# OPERATING CONDITIONS
# ============================================================

def update_operating_conditions(
    machine,
    step,
    machine_id,
    simulated_time,
):
    """
    Update workload, ambient conditions and disturbances.

    In presentation mode:
        Workload follows the automatic cycle.

    In normal mode:
        Workload changes randomly over time.
    """

    # --------------------------------------------------------
    # WORKLOAD
    # --------------------------------------------------------

    if PRESENTATION_MODE:

        machine["target_load"] = (
            get_presentation_load(
                machine_id,
                simulated_time,
            )
        )

    else:

        machine["load_change_timer"] -= step

        if machine["load_change_timer"] <= 0:

            operating_mode = random.choices(
                ["normal", "light", "heavy"],
                weights=[65, 15, 20],
                k=1,
            )[0]

            if operating_mode == "light":

                machine["target_load"] = (
                    random.uniform(
                        0.05,
                        0.30,
                    )
                )

            elif operating_mode == "heavy":

                machine["target_load"] = (
                    random.uniform(
                        0.75,
                        1.00,
                    )
                )

            else:

                machine["target_load"] = (
                    random.uniform(
                        0.25,
                        0.75,
                    )
                )

            machine["load_change_timer"] = (
                random.uniform(
                    30.0,
                    180.0,
                )
            )

    # --------------------------------------------------------
    # AMBIENT TEMPERATURE VARIATION
    # --------------------------------------------------------

    machine["ambient_change_timer"] -= step

    if machine["ambient_change_timer"] <= 0:

        machine["ambient_offset"] = (
            random.uniform(
                -1.2,
                1.2,
            )
        )

        machine["ambient_change_timer"] = (
            random.uniform(
                90.0,
                300.0,
            )
        )

    # --------------------------------------------------------
    # OPERATING DISTURBANCES
    # --------------------------------------------------------

    machine["next_disturbance_timer"] -= step

    if (
        machine["next_disturbance_timer"] <= 0
        and machine["disturbance_timer"] <= 0
    ):

        machine["disturbance"] = random.choice(
            [-1.0, -0.6, 0.6, 1.0]
        )

        machine["disturbance_timer"] = (
            random.uniform(
                15.0,
                75.0,
            )
        )

        machine["next_disturbance_timer"] = (
            random.uniform(
                120.0,
                480.0,
            )
        )

    if machine["disturbance_timer"] > 0:

        machine["disturbance_timer"] -= step

        if machine["disturbance_timer"] <= 0:
            machine["disturbance"] = 0.0


# ============================================================
# TOOL WEAR CALCULATION
# ============================================================

def calculate_tool_wear_increment(machine, step):
    """
    Calculate tool wear based on simulated operating time,
    workload and thermal stress.

    No artificial failure probabilities are introduced.
    """

    load = clamp(
        machine["load"],
        0.0,
        1.0,
    )

    temperature_difference = (
        machine["process"]
        - machine["air"]
    )

    thermal_stress = clamp(
        (temperature_difference - 10.0) / 2.5,
        0.0,
        1.0,
    )

    wear_multiplier = (
        0.25
        + 1.5 * (load ** 1.5)
        + 0.25 * thermal_stress
    )

    wear_increment = (
        step / 60.0
    ) * wear_multiplier

    return wear_increment * float(machine.get("wear_rate", 1.0))


# ============================================================
# TOOL REPLACEMENT
# ============================================================

def replace_tool_if_required(
    machine,
    machine_id,
):
    """
    Replace a tool only when automatic maintenance is enabled.
    """

    if (
        machine["wear"]
        >= machine["tool_replacement_wear"]
    ):

        previous_wear = machine["wear"]

        machine["wear"] = 0.0

        machine["tool_replacement_wear"] = (
            random.uniform(
                TOOL_REPLACEMENT_MIN,
                TOOL_REPLACEMENT_MAX,
            )
        )

        logger.info(
            "%s: tool replaced at %.4f min",
            machine_id,
            previous_wear,
        )


# ============================================================
# UPDATE MACHINE SENSORS
# ============================================================

def update_machine(
    machine,
    simulated_seconds,
    machine_id,
    simulated_time=0.0,
):
    """
    Update all machine sensors.

    Uses short integration steps to keep changes smooth
    even when SIMULATION_SPEED is high.
    """

    remaining = max(
        0.0,
        float(simulated_seconds),
    )

    current_time = (
        simulated_time - remaining
    )

    while remaining > 0:

        step = min(
            3.0,
            remaining,
        )

        remaining -= step
        current_time += step

        factor = step / 3.0

        noise_scale = math.sqrt(
            factor
        )

        # ----------------------------------------------------
        # 1. OPERATING CONDITIONS
        # ----------------------------------------------------

        update_operating_conditions(
            machine,
            step,
            machine_id,
            current_time,
        )

        # ----------------------------------------------------
        # 2. WORKLOAD
        # ----------------------------------------------------

        machine["load"] += (
            (1.0 - math.exp(-step / 25.0))
            * (
                machine["target_load"]
                - machine["load"]
            )
            + random.gauss(
                0.0,
                float(machine.get("load_volatility", 0.014)),
            ) * noise_scale
        )

        machine["load"] = clamp(
            machine["load"],
            0.0,
            1.0,
        )

        load = machine["load"]

        # ----------------------------------------------------
        # 3. AIR TEMPERATURE
        # ----------------------------------------------------

        ambient_target = (
            machine["ambient"]
            + machine["ambient_offset"]
        )

        machine["air"] += (
            0.018
            * factor
            * (
                ambient_target
                - machine["air"]
            )
            + random.gauss(
                0.0,
                0.035,
            ) * noise_scale
        )

        machine["air"] = clamp(
            machine["air"],
            295.0,
            304.5,
        )

        # ----------------------------------------------------
        # 4. ROTATIONAL SPEED
        # ----------------------------------------------------

        wear_excess = max(0.0, machine["wear"] - 100.0)

        target_rpm = (
            machine["rpm_base"]
            - machine["rpm_load_effect"] * load
            - machine["disturbance"] * 55.0
            - 0.025 * wear_excess
        )

        machine["rpm"] += (
            0.18
            * factor
            * (
                target_rpm
                - machine["rpm"]
            )
            + random.gauss(
                0.0,
                7.0,
            ) * noise_scale
        )

        machine["rpm"] = clamp(
            machine["rpm"],
            1150.0,
            1800.0,
        )

        # ----------------------------------------------------
        # 5. TORQUE
        # ----------------------------------------------------

        target_torque = (
            machine["torque_base"]
            + machine["torque_load_effect"] * load
            + machine["disturbance"] * 3.0
            + machine.get("wear_torque_effect", 0.0) * wear_excess
        )

        machine["torque"] += (
            0.18
            * factor
            * (
                target_torque
                - machine["torque"]
            )
            + random.gauss(
                0.0,
                0.7,
            ) * noise_scale
        )

        machine["torque"] = clamp(
            machine["torque"],
            10.0,
            75.0,
        )

        # ----------------------------------------------------
        # 6. PROCESS TEMPERATURE
        # ----------------------------------------------------

        current_delta = (
            machine["process"]
            - machine["air"]
        )

        target_delta = (
            machine["delta_base"]
            - machine["delta_load_effect"] * load
            - machine["disturbance"] * 0.45
            + machine.get("wear_heat_effect", 0.0) * wear_excess
        )

        target_delta = clamp(
            target_delta,
            7.0,
            12.5,
        )

        new_delta = (
            current_delta
            + machine["cooling_response"]
            * factor
            * (
                target_delta
                - current_delta
            )
            + random.gauss(
                0.0,
                0.10,
            ) * noise_scale
        )

        new_delta = clamp(
            new_delta,
            7.0,
            12.5,
        )

        machine["process"] = (
            machine["air"]
            + new_delta
        )

        # ----------------------------------------------------
        # 7. TOOL WEAR
        # ----------------------------------------------------

        wear_increment = (
            calculate_tool_wear_increment(
                machine,
                step,
            )
        )

        machine["wear"] += wear_increment

        # Never cap tool wear at 195 minutes.

        if machine_id == "M02":

            logger.debug(
                "M02 wear increment: %.6f | "
                "Accumulated wear: %.6f",
                wear_increment,
                machine["wear"],
            )

        # ----------------------------------------------------
        # 8. OPTIONAL TOOL REPLACEMENT
        # ----------------------------------------------------

        if AUTO_TOOL_REPLACEMENT:

            replace_tool_if_required(
                machine,
                machine_id,
            )


# ============================================================
# CREATE SUPABASE READING
# ============================================================

def create_reading(
    machine_id,
    machine,
    timestamp,
):
    """
    Generate one machine reading.

    ML:
        Determines overall machine status.

    HDF/PWF/TWF:
        Remain independent diagnostic indicators.
    """

    # --------------------------------------------------------
    # RULE-BASED INDICATORS
    # --------------------------------------------------------

    indicators = calculate_indicators(
        machine
    )



    print(
         f"[HDF DEBUG] {machine_id} | "
         f"Load: {machine['load']:.2f} | "
         f"Delta: {machine['process'] - machine['air']:.2f} K | "
         f"RPM: {machine['rpm']:.1f} | "
         f"HDF: {indicators['hdf_status']}",
         flush=True,
     )
    # --------------------------------------------------------
    # RANDOM FOREST PREDICTION
    # --------------------------------------------------------

    prediction = predict_failure(
        machine
    )

    if not isinstance(indicators, dict):
        raise TypeError(
            "calculate_indicators must return a dictionary"
        )

    if not isinstance(prediction, dict):
        raise TypeError(
            "predict_failure must return a dictionary"
        )

    probability = float(
        prediction["failure_probability"]
    )

    if (
        not math.isfinite(probability)
        or not 0.0 <= probability <= 1.0
    ):
        raise ValueError(
            f"Invalid ML probability: {probability}"
        )

    # --------------------------------------------------------
    # UPDATE OVERALL ML STATUS
    # --------------------------------------------------------

    previous_status = machine.get(
        "machine_status",
        "Normal",
    )

    status, recovery_count = update_machine_status(
        probability=probability,
        previous_status=previous_status,
        recovery_count=machine.get(
            "recovery_count",
            0,
        ),
    )

    machine["machine_status"] = status
    machine["recovery_count"] = recovery_count

    # --------------------------------------------------------
    # CHECK DATABASE FIELD CONFLICTS
    # --------------------------------------------------------

    overlap = (
        set(prediction)
        & set(indicators)
    )

    if overlap:
        raise ValueError(
            f"Duplicate prediction fields: {overlap}"
        )

    # --------------------------------------------------------
    # BUILD DATABASE READING
    # --------------------------------------------------------

    reading = {
        "machine_id": machine_id,

        "recorded_at": timestamp,

        "air_temperature": round(
            machine["air"],
            2,
        ),

        "process_temperature": round(
            machine["process"],
            2,
        ),

        "rpm": round(
            machine["rpm"],
            2,
        ),

        "torque": round(
            machine["torque"],
            2,
        ),

        # Four decimals make small wear changes visible.
        "tool_wear": round(
            machine["wear"],
            4,
        ),

        # Original Random Forest outputs.
        **prediction,

        # Final status with hysteresis.
        "machine_status": status,

        # Independent diagnostic indicators.
        **indicators,

    

    
    }

    return reading


# ============================================================
# MAIN SIMULATOR LOOP
# ============================================================

def run_simulator():
    """
    Run the continuous MachWatch AI simulation.
    """

    machines = initialize_machines()

    simulated_time = 0.0

    logger.info(
        "MachWatch AI dynamic simulator started"
    )

    logger.info(
        "Presentation mode: %s",
        PRESENTATION_MODE,
    )

    logger.info(
        "Demo mode: %s",
        DEMO_MODE,
    )

    logger.info(
        "Simulation speed: %.1fx",
        SIMULATION_SPEED,
    )

    logger.info(
        "Presentation cycle: %.1f simulated seconds",
        PRESENTATION_CYCLE_SECONDS,
    )

    logger.info(
        "Number of machines: %d",
        len(machines),
    )

    logger.info(
        "Database interval: %.1f seconds",
        INTERVAL,
    )

    logger.info(
        "Auto tool replacement: %s",
        AUTO_TOOL_REPLACEMENT,
    )

    last_update = time.monotonic()

    try:

        while True:

            cycle_start = time.monotonic()

            elapsed = (
                cycle_start - last_update
            )

            last_update = cycle_start

            elapsed = clamp(
                elapsed,
                0.0,
                MAX_ELAPSED_SECONDS,
            )

            simulated_seconds = (
                elapsed * SIMULATION_SPEED
            )

            simulated_time += simulated_seconds

            timestamp = (
                datetime.now(timezone.utc)
                .isoformat()
            )

            readings = []

            # ------------------------------------------------
            # UPDATE ALL FOUR MACHINES
            # ------------------------------------------------

            for machine_id, machine in machines.items():

                update_machine(
                    machine=machine,
                    simulated_seconds=simulated_seconds,
                    machine_id=machine_id,
                    simulated_time=simulated_time,
                )

                reading = create_reading(
                    machine_id=machine_id,
                    machine=machine,
                    timestamp=timestamp,
                )

                readings.append(reading)

            # ------------------------------------------------
            # SAVE TO SUPABASE
            # ------------------------------------------------

            try:

                save_readings(
                    readings
                )

                logger.info(
                    "Saved %d machine readings",
                    len(readings),
                )

                # --------------------------------------------
                # LIVE MACHINE LOGGING
                # --------------------------------------------

                for reading in readings:

                    logger.info(
                        "%s | "
                        "Air %.2f K | "
                        "Process %.2f K | "
                        "RPM %.1f | "
                        "Torque %.2f Nm | "
                        "Wear %.4f min | "
                        "ML %.2f%% | "
                        "Status %s | "
                        "HDF %s | "
                        "PWF %s | "
                        "TWF %s",
                        reading["machine_id"],
                        reading["air_temperature"],
                        reading["process_temperature"],
                        reading["rpm"],
                        reading["torque"],
                        reading["tool_wear"],
                        reading["failure_probability"] * 100,
                        reading["machine_status"],
                        reading["hdf_status"],
                        reading["pwf_status"],
                        reading["tool_wear_status"],
                    )

            except Exception:

                logger.exception(
                    "Supabase database write failed"
                )

            # ------------------------------------------------
            # MAINTAIN REFRESH INTERVAL
            # ------------------------------------------------

            processing_time = (
                time.monotonic()
                - cycle_start
            )

            sleep_time = max(
                0.0,
                INTERVAL - processing_time,
            )

            time.sleep(
                sleep_time
            )

    except KeyboardInterrupt:

        logger.info(
            "MachWatch AI simulator stopped"
        )


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    print("===== MACHWATCH MAIN STARTED =====", flush=True)
    run_simulator()
