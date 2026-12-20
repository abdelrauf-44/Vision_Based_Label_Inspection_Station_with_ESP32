import time
import random
from itertools import cycle

from pyModbusTCP.server import ModbusServer


# 1. Initialize the Modbus TCP server
# Setting no_block=True lets the server run in a background thread.
# Listen on all network interfaces so the ESP32 can connect using the PC's IP.
# mb.connect(remote) in the ESP32 sketch uses the standard Modbus TCP port 502.
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 502
HOLDING_REGISTER_ADDRESS = 528  # Must match REG in the ESP32 sketch (zero-based).
COIL_ADDRESS = 0  # Coils 0 and 1 contain bottle presence and label presence.
inspection_states = cycle([
    ("No bottle", [False, False]),
    ("Unlabeled bottle", [True, False]),
    ("Labeled bottle", [True, True]),
])
server = ModbusServer(host=SERVER_HOST, port=SERVER_PORT, no_block=True)

try:
    print(f"Starting Modbus server on {SERVER_HOST}:{SERVER_PORT}...")
    server.start()
    print("Server is online and listening.")

    while True:
        # 2. Simulate updating internal server data (Data Store)
        # Write a random integer (0-100) into the register read by the ESP32.
        simulated_sensor_value = random.randint(0, 100)
        state, simulated_coils = next(inspection_states)
        # Access the server's application space data store
        server.data_bank.set_holding_registers(
            HOLDING_REGISTER_ADDRESS, [simulated_sensor_value]
        )
        server.data_bank.set_coils(COIL_ADDRESS, simulated_coils)
        
        print(
            f"Updated Holding Register [{HOLDING_REGISTER_ADDRESS}] "
            f"with value: {simulated_sensor_value}"
        )
        print(
            f"{state}: Coil 0 = {int(simulated_coils[0])}, "
            f"Coil 1 = {int(simulated_coils[1])}"
        )

        # 3. Read back what a client might have written to another register
        # Let's check if a client wrote something to Holding Register address 1
        client_write_check = server.data_bank.get_holding_registers(1, 1)
        if client_write_check:
            print(f"Current value in Holding Register [1]: {client_write_check[0]}")

        time.sleep(2.0)

except KeyboardInterrupt:
    print("\nShutting down the server...")
finally:
    server.data_bank.set_coils(COIL_ADDRESS, [False, False])
    server.stop()
    print("Server is offline.")
