# # air_t = float(input("Enter the air temperature in Fahrenheit: "))
# # process_t = float(input("Enter the process temperature in Fahrenheit: "))
# # rpm =  int(input("Enter the RPM: "))

# # T  = process_t - air_t



# # if T < 8.6 and rpm < 1380:
# #     print("RED")

# # elif T < 9.6 and rpm < 1480:
# #     print("ORANGE")

# # else:
# #     print("GREEN")



# import random

# for reading in range(1, 21):

#     # Simulated sensor readings
#     air_t = round(random.uniform(295, 305), 1)

#     # Process temperature is higher than air temperature
#     process_t = round(air_t + random.uniform(7, 12), 1)

#     # RPM sensor
#     rpm = random.randint(1299, 1700)

#     # Calculate temperature difference
#     T = process_t - air_t

#     # HDF indicator
#     if T < 8.6 and rpm < 1380:
#         status = "RED"

#     elif T < 9.6 and rpm < 1480:
#         status = "ORANGE"

#     else:
#         status = "GREEN"

#     print(f"\nReading {reading}")
#     print(f"Air Temperature: {air_t} K")
#     print(f"Process Temperature: {process_t} K")
#     print(f"Temperature Difference: {T:.1f} K")
#     print(f"RPM: {rpm}")
#     print(f"HDF Status: {status}")




import random
import time

for reading in range(1, 21):

    # Simulate sensor readings
    air_t = round(random.uniform(295, 305), 1)

    # Process temperature is higher than air temperature
    process_t = round(air_t + random.uniform(7, 12), 1)

    # RPM sensor
    rpm = random.randint(1299, 1700)

    # Calculate temperature difference
    T = process_t - air_t

    # HDF indicator
    if T < 8.6 and rpm < 1380:
        status = "RED"

    elif T < 9.6 and rpm < 1480:
        status = "ORANGE"

    else:
        status = "GREEN"

    # Display current sensor reading
    print(f"\nReading {reading}")
    print(f"Air Temperature: {air_t} K")
    print(f"Process Temperature: {process_t} K")
    print(f"Temperature Difference: {T:.1f} K")
    print(f"RPM: {rpm}")
    print(f"HDF Status: {status}")
    print("-" * 40)

    # Wait 3 seconds before next sensor reading
    time.sleep(3)