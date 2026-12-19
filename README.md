# Vision-Based Label Inspection Station with ESP32

ESP32 firmware and Python computer-vision/Modbus TCP scripts.

## ESP32 setup

1. Copy `secrets.example.h` to `secrets.h` and enter your Wi-Fi settings.
   The local `secrets.h` file is ignored by Git.
2. Open `Vision_Based_Label_Inspection_Station_with_ESP32.ino` in Arduino IDE.
3. Install the ESP32 board package and the library providing `ModbusIP_ESP8266.h`.
4. Set `remote` in the sketch to the computer running the Modbus TCP server,
   select your ESP32 board and port, then upload.

## Python scripts

- `yolo_model_detection.py`: webcam person detection/tracking with a Modbus TCP
  server. Uses `yolo26n.onnx` and currently requests CUDA inference.
- `modbus_tcp_client_test.py`: simulated Modbus TCP server values for testing.

Use an isolated Python environment with `opencv-python`, `pyModbusTCP`, and
`ultralytics`, plus the ONNX runtime appropriate for your inference device.
The included model files are tracked; environments and generated outputs are not.
