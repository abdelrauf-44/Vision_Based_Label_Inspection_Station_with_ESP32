# Vision-Based Label Inspection Station with ESP32

**Real-time bottle inspection · YOLO26 computer vision · Dual-core FreeRTOS firmware · Modbus TCP**

![Prototype](https://img.shields.io/badge/status-functional%20prototype-2563eb)
![Vision](https://img.shields.io/badge/vision-YOLO26-475569)
![Embedded](https://img.shields.io/badge/embedded-ESP32%20%7C%20FreeRTOS-0f766e)
![Classifier test accuracy](https://img.shields.io/badge/test%20accuracy-96.77%25-15803d)

![System overview showing a camera, PC-hosted YOLO detection and classification, and an ESP32 receiving the two inspection coils over Modbus TCP](docs/assets/system-overview.svg)

A computer vision inspection station that detects bottles, determines whether they have a label, and communicates the result to an ESP32 controller. The project combines a PC-hosted Python vision pipeline with an embedded FreeRTOS application for inspection indicators and motor control.

**Current stage:** functional software prototype. Both models have been exercised on recorded video frames, all three inspection states were verified with a local Modbus TCP client, and the updated ESP32 firmware compiles successfully. Physical station testing is the next milestone.

[Architecture](#system-architecture) · [AI models](#ai-models-and-evaluation) · [Firmware](#esp32-firmware) · [Getting started](#getting-started) · [Model updates](#updating-the-models)

## System architecture

```mermaid
flowchart LR
    Camera["USB webcam<br/>1280 × 720"] --> Detector["YOLO26m<br/>Bottle detection"]
    Detector --> Select["Bottle selection<br/>and crop"]
    Select -->|Valid crop| Classifier["YOLO26n-cls<br/>Label classification"]
    Select -->|No valid crop| State["Inspection state"]
    Classifier --> State
    State --> UI["Live OpenCV<br/>inspection dashboard"]
    State --> Server["Python Modbus TCP server<br/>Coils 0–1"]
    Server -->|"Wi-Fi · TCP 502"| ESP["ESP32 client<br/>FreeRTOS"]
    ESP --> LEDs["LED indicators"]
    ESP --> Motor["Motor outputs<br/>and hardware timer"]
```

### Inspection pipeline

1. Capture a camera frame and run bottle detection.
2. Select a valid bottle crop, preferring the recently selected bottle when it remains nearby.
3. Predict the bottle's label status and classification confidence.
4. Update the video dashboard and publish both Modbus coils together.
5. The ESP32 reads both coils and updates its inspection indicators. Its existing motor-control task also consumes the bottle-presence state.

The pipeline uses CUDA when available and falls back to CPU inference.

## AI models and evaluation

The deployed vision pipeline uses two separate PyTorch checkpoints.

| Stage | Architecture | Input size | Weight file |
| --- | --- | ---: | --- |
| Object detection | [Pretrained YOLO26m](models/detection/README.md), bottle class | 960 | [yolo26m.pt](models/detection/yolo26m.pt) (42.2 MiB) |
| Image classification | [YOLO26n-cls](models/classification/README.md), fine-tuned on bottle crops | 224 | [best.pt](models/classification/best.pt) (3.04 MiB) |

The detector applies a default confidence threshold of 0.25. The classifier selects its highest-probability class, either `labeled` or `unlabeled`.

### Dataset

The classification dataset was constructed from two recorded videos containing labeled and unlabeled bottles. YOLO26m bounding boxes were used to extract bottle crops, which were divided into training, validation, and test splits. The data below reflects the image files available at evaluation time.

| Split | Labeled | Unlabeled | Total |
| --- | ---: | ---: | ---: |
| Training | 275 | 275 | 550 |
| Validation | 47 | 47 | 94 |
| Test | 14 | 17 | 31 |
| **Total** | **336** | **339** | **675** |

The original videos and image dataset are held separately from the software repository.

### Training configuration

| Parameter | Value |
| --- | --- |
| Initial checkpoint | YOLO26n-cls |
| Image size | 224 × 224 |
| Optimizer | AdamW |
| Batch size | 32 |
| Maximum epochs | 40 |
| Early-stopping patience | 10 |
| Seed | 42 |
| Recorded epochs | 12 |
| Best recorded validation top-1 accuracy | 100% |

The complete [training configuration](models/classification/training_config.yaml), [epoch history](models/classification/results.csv), [test metrics](models/classification/test_metrics.json), and [classifier model card](models/classification/README.md) are stored alongside the weights.

### Results

**96.77% held-out test accuracy (30 of 31 bottle crops classified correctly).**

![Training validation accuracy over twelve recorded epochs and held-out test confusion matrix showing thirteen labeled bottles and seventeen unlabeled bottles classified correctly](docs/assets/model-evaluation.png)

| Actual class | Predicted labeled | Predicted unlabeled |
| --- | ---: | ---: |
| Labeled | 13 | 1 |
| Unlabeled | 0 | 17 |

The test crops come from the same two source videos as the training dataset, so these results describe the available held-out crops. Evaluation on additional bottles, backgrounds, lighting conditions, and camera positions is still required.

### Live inspection dashboard

The OpenCV interface includes:

- Color-coded bottle detection corners and a live camera view.
- Label prediction, top-1 confidence, and a confidence bar.
- The current crop sent to the classifier.
- Both live Modbus coil values.

Green represents a labeled bottle, amber represents an unlabeled bottle, and the panel shows no detection when no valid crop is available.

## ESP32 firmware

The [current ESP32 sketch](Vision_Based_Label_Inspection_Station_with_ESP32_new_struture/Vision_Based_Label_Inspection_Station_with_ESP32_new_struture.ino) is structured around FreeRTOS. Network communication runs on core 0, while serial processing and output control run on core 1. FreeRTOS queues transfer control commands and diagnostic messages between tasks.

```mermaid
flowchart TD
    Server["PC Modbus TCP server"]

    subgraph ESP["ESP32 DevKit"]
        subgraph Core0["Core 0 · Network"]
            Net["wifi_TCP<br/>Wi-Fi, coil polling, Modbus replies"]
        end
        subgraph Core1["Core 1 · Application"]
            Serial["print_serial<br/>Serial commands and logs"]
            Output["output<br/>Inspection state and motor control"]
        end

        Queue["output_queue<br/>Control commands"]
        Logs["serial_log_queue<br/>Diagnostic messages"]
        Timer["Hardware timer<br/>10 MHz"]
        Net --> Queue
        Net --> Logs
        Serial --> Queue
        Queue --> Output
        Output --> Logs
        Logs --> Serial
        Output <--> Timer
    end

    Server -->|"Read coils 0–1"| Net
    Net --> Green["GPIO 16<br/>Label LED"]
    Output --> Board["GPIO 2 / GPIO 17<br/>Detection / connection LEDs"]
    Output --> Motor["GPIO 22 / GPIO 19<br/>Motor outputs"]
```

### GPIO assignments

| GPIO | Signal | Function |
| ---: | --- | --- |
| 2 | Onboard LED | Bottle presence |
| 16 | Green LED | Labeled bottle |
| 17 | Yellow LED | Modbus server disconnected |
| 5 | PWM output | PWM LED, configured in firmware |
| 22 | Motor IN1 | Motor control output |
| 19 | Motor IN2 | Motor control output |

The firmware also implements serial `start` and `stop` motor commands, a hardware-timed run interval, and a connection status indicator.

### Firmware build

| Board and toolchain | Result |
| --- | --- |
| ESP32 Dev Module, Arduino ESP32 core 3.3.7 | Build successful |
| Program storage | 936,987 bytes (71%) |
| Global variables | 47,028 bytes (14%) |

These figures are from the successful build of the two-coil firmware. Upload and verification on the complete physical station remain pending.

## Modbus TCP interface

The PC acts as the server and the ESP32 acts as the client.

| Parameter | Value |
| --- | --- |
| Server | Computer running `yolo_model_detection.py` |
| Transport | Wi-Fi / TCP |
| Port | 502 |
| Function | Read Coils (01) |
| Start address | 0 |
| Quantity | 2 |

| Inspection state | Coil 0 — bottle present | Coil 1 — label present |
| --- | :---: | :---: |
| No bottle | 0 | 0 |
| Unlabeled bottle | 1 | 0 |
| Labeled bottle | 1 | 1 |

The server writes the adjacent coils together after each processed frame. The ESP32 reads them in a single request, and GPIO 16 clears on an unlabeled bottle, no detection, failed read, or connection loss.

Holding register 528 is retained by the firmware and simulator for compatibility. The live vision server publishes the inspection result through coils.

## Getting started

### 1. Clone and install the Python software

```powershell
git clone https://github.com/abdelrauf-44/Vision_Based_Label_Inspection_Station_with_ESP32.git
cd Vision_Based_Label_Inspection_Station_with_ESP32
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The tested development environment is Windows, Python 3.14.4, Ultralytics 8.4.234, and PyTorch 2.11.0 (CUDA 12.8). For a GPU-enabled installation, follow the [PyTorch installation instructions](https://pytorch.org/get-started/locally/) for the appropriate CUDA build.

### 2. Run the vision inspection server

Both deployed model files are included in `models/` and are resolved relative to the Python script.

```powershell
.\.venv\Scripts\python.exe yolo_model_detection.py
```

| Argument | Default | Description |
| --- | --- | --- |
| `--camera` | `1` | Windows DirectShow camera index |
| `--confidence` | `0.25` | Minimum bottle detection confidence |
| `--detector` | `models/detection/yolo26m.pt` | Detection checkpoint |
| `--classifier` | `models/classification/best.pt` | Classification checkpoint |

Press **Q** or **Esc** to close the live preview.

### 3. Configure the ESP32 client

1. Install Arduino IDE and the ESP32 board package.
2. Install the [modbus-esp8266](https://github.com/emelianov/modbus-esp8266) library, which provides `ModbusIP_ESP8266.h`.
3. Open the [current FreeRTOS firmware sketch](Vision_Based_Label_Inspection_Station_with_ESP32_new_struture/Vision_Based_Label_Inspection_Station_with_ESP32_new_struture.ino).
4. Copy `secrets.example.h` into the sketch folder as `secrets.h` and set your Wi-Fi credentials. This file is ignored by Git.
5. Set `modbus_server` to the computer's LAN IP address. The ESP32 and computer must be on the same reachable network, with TCP port 502 available to the client.
6. Select the ESP32 Dev Module and correct serial port, then compile and upload.

<details>
<summary><strong>Test the LEDs and communication without running the camera</strong></summary>

Run the simulator in place of the vision server. It cycles through no-bottle, unlabeled-bottle, and labeled-bottle states every two seconds.

```powershell
.\.venv\Scripts\python.exe modbus_tcp_client_test.py
```

The simulator and vision program both use port 502, so start one at a time.

</details>

## Repository structure

```text
.
├── README.md
├── requirements.txt
├── yolo_model_detection.py
├── modbus_tcp_client_test.py
├── secrets.example.h
├── Vision_Based_Label_Inspection_Station_with_ESP32.ino
├── Vision_Based_Label_Inspection_Station_with_ESP32_new_struture/
│   └── Vision_Based_Label_Inspection_Station_with_ESP32_new_struture.ino
├── models/
│   ├── UPSTREAM-LICENSE
│   ├── detection/
│   │   ├── README.md
│   │   └── yolo26m.pt
│   ├── classification/
│   │   ├── best.pt
│   │   ├── README.md
│   │   ├── training_config.yaml
│   │   ├── results.csv
│   │   └── test_metrics.json
│   └── legacy/
│       ├── yolo26n.pt
│       └── yolo26n.onnx
└── docs/
    ├── assets/
    │   ├── system-overview.svg
    │   └── model-evaluation.png
    └── generate_evaluation_plot.py
```

The root ESP32 sketch and archived YOLO26n checkpoints preserve earlier development versions. The active firmware is the FreeRTOS sketch in the nested sketch folder.

## Updating the models

### Replace the deployed checkpoints

The default weights use stable paths so updates do not require changing the Python code.

1. Train or obtain the replacement detector or classifier.
2. Verify that the detector contains a `bottle` class and the classifier has exactly the `labeled` and `unlabeled` classes.
3. Replace the corresponding checkpoint under `models/detection/` or `models/classification/`.
4. Update the training configuration and evaluation records in the classification folder.
5. Regenerate the chart and update the reported metrics in this README.

To test a new checkpoint before replacing the deployed version, pass its path directly.

```powershell
.\.venv\Scripts\python.exe yolo_model_detection.py --classifier path\to\candidate.pt
```

To regenerate the evaluation figure from the saved metrics:

```powershell
.\.venv\Scripts\python.exe docs\generate_evaluation_plot.py
```

## Validation and project status

| Component | Status |
| --- | --- |
| Bottle detection and classification on recorded frames | Verified |
| Classification metrics | Recorded for held-out test crops |
| OpenCV live dashboard rendering | Verified on recorded frames |
| All three Modbus states | Verified using a local TCP client |
| Modbus hardware bring-up simulator | Verified all three states and reset |
| Dual-core ESP32 firmware | Compiled successfully |
| Live webcam, ESP32 LEDs, and motor on the complete station | Hardware verification pending |

## Credits and model licensing

Built with [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/), [PyTorch](https://pytorch.org/), [OpenCV](https://opencv.org/), [pyModbusTCP](https://github.com/sourceperl/pyModbusTCP), [Arduino-ESP32](https://github.com/espressif/arduino-esp32), and [modbus-esp8266](https://github.com/emelianov/modbus-esp8266).

Ultralytics publishes its YOLO models and trained weights under its default AGPL-3.0 terms or an applicable commercial license. See the [Ultralytics licensing information](https://www.ultralytics.com/license) and the included [upstream license text](models/UPSTREAM-LICENSE).
