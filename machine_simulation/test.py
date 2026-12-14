from Backend_engineering.indicators_calculation import calculate_indicators
machine = {
    "air": 300,
    "process": 308,
    "rpm": 1300,
    "torque": 45,
    "wear": 100,
}

print(calculate_indicators(machine))