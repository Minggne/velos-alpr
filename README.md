# Velos — Vehicle Tracking & ALPR

A vehicle tracking and automatic license plate recognition system for images, videos, and live camera streams.

![YOLO](https://img.shields.io/badge/YOLO-Ultralytics-111F68?logo=yolo&logoColor=white)
![ByteTrack](https://img.shields.io/badge/Tracking-ByteTrack-2E8B57)
![OpenCV](https://img.shields.io/badge/OpenCV-Image%20Processing-5C3EE8?logo=opencv&logoColor=white)
![ONNX Runtime](https://img.shields.io/badge/OCR-ONNX%20Runtime-005CED?logo=onnx&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-HTML%20%7C%20CSS%20%7C%20JavaScript-E34F26?logo=html5&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)

## Overview

Velos is an Automatic License Plate Recognition (ALPR) application integrated with vehicle tracking. A YOLO-based detector localizes vehicles and license plates; ByteTrack maintains consistent vehicle identities across frames; and an OCR module recognizes the plate characters. Results are aggregated per track, presented through a web interface, and persisted in SQLite together with the associated images and videos stored on disk.

## Key Features

- Single-image analysis with visualization of vehicle locations, license plates, and OCR results.
- Background-job video processing with progress monitoring and playback of annotated videos.
- Live camera/webcam stream ingestion with MJPEG-based display.
- Multi-frame vehicle tracking using ByteTrack, with OCR results aggregated per track.
- Normalization and format validation of Vietnamese license plates, with low-confidence characters flagged.
- Vehicle record logging, result filtering and searching, CSV export, and statistical summaries.

![ALPR Pipeline Architecture](/alpr_pipeline.svg)

## Application Architecture

```text
User
    → Web interface (HTML, CSS, JavaScript)
    → FastAPI backend
    → ALPR pipeline (YOLO, ByteTrack, OCR)
    → Result visualization and persistence to SQLite / media storage
```

## Technology Stack

| Component | Technology | Role |
|---|---|---|
| Frontend | Plain HTML, CSS, JavaScript | Dashboard interface, data loading, and result presentation |
| Backend | Python, FastAPI, Uvicorn | REST API, processing orchestration, and serving of the interface and media |
| Object detection | Ultralytics YOLO | Detection of vehicles and license plates |
| Object tracking | ByteTrack (via Ultralytics) | Maintaining vehicle track IDs across frames |
| OCR | fast-plate-ocr | Character recognition on cropped plate images |
| Database | SQLite | Storage of records and jobs, with image/video files kept on disk |
| Live video streaming | MJPEG over HTTP | Delivery of camera frames to the browser |

## Directory Structure

```text
alpr/
├── alpr/                 # Core recognition modules: detector, pipeline, OCR, tracking, post-processing
├── app/                  # FastAPI backend, job/live-stream management, database, and frontend
├── configs/              # Model, pipeline, and ByteTrack configurations
├── data/                 # Input data, including data/test/
├── outputs/              # Processing results, including outputs/demo/
├── scripts/              # Demo scripts and command-line utilities
├── tests/                # Tests
├── alpr_pipeline.svg     # ALPR pipeline architecture diagram
├── .gitignore            # Files and directories excluded from version control
├── LICENSE               # Project license
├── requirements.txt      # Python package dependencies
└── README.md             # Project documentation
```

Virtual environment directories, model weights, auxiliary data, and fine-tuning notebooks are omitted from the abridged directory tree. Model weights are referenced in `configs/default.yaml` (by default `models/best.pt` and `models/yolo11s.pt`) and must be present at the corresponding paths at runtime.

## Requirements

- Python 3.10 or later (the project is currently developed with Python 3.10).
- The packages listed in `requirements.txt`.
- Detector weights located at the paths specified in the configuration.
- A CUDA-enabled GPU is optional. By default, the detector is assigned to device `0` while the OCR module runs on the CPU. The device settings can be adjusted in `configs/default.yaml` to suit the deployment environment.

Main packages: `ultralytics`, `fast-plate-ocr[onnx]`, `opencv-python`, `numpy`, `pyyaml`, `fastapi`, `uvicorn`, `python-multipart`, `imageio-ffmpeg`.

## Environment Setup

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation of the virtual environment, invoke the Python interpreter inside `.venv` directly, or adjust the execution policy according to your system configuration.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Usage

### Image Demo

```bash
python -m scripts.demo --source "data\test\test.png" --show
```

Ensure that the sample image exists at this path before running the command. The `data/test/` directory does not currently contain a `test.png` file. On macOS/Linux, use the corresponding path, for example `data/test/test.png`.

### Running the Web Application Locally

```bash
python -m app
```

Once the server has started, open `http://127.0.0.1:8000`. The FastAPI API documentation is available at `http://127.0.0.1:8000/docs`.

## YOLOv11 Fine-Tuning Results

Evaluation results on the validation set after fine-tuning:

| Class | Images | Instances | Precision (P) | Recall (R) | mAP@0.5 | mAP@0.5:0.95 |
|:-----:|:------:|:---------:|:-------------:|:----------:|:-------:|:------------:|
| All   | 73     | 94        | 0.983         | 0.926      | 0.970   | 0.736        |

## Demo Results

| Input image | Recognition output |
|---|---|
| ![Input image 119.jpg](data/test/119.jpg) | ![Output image 119_out.jpg](outputs/demo/119_out.jpg) |

For video input, see the demonstration at: https://drive.google.com/file/d/1ijC4HblRdBfkGA7W7-r8TuzzjwB1xPb1/view?usp=sharing

## License

This project is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

This project uses [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), which is licensed under AGPL-3.0.

See the [LICENSE](./LICENSE) file for details.
