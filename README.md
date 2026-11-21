# Velos — Vehicle Tracking & ALPR

Hệ thống theo dõi phương tiện và nhận diện biển số từ ảnh, video và camera trực tiếp.

![YOLO](https://img.shields.io/badge/YOLO-Ultralytics-111F68?logo=yolo&logoColor=white)
![ByteTrack](https://img.shields.io/badge/Tracking-ByteTrack-2E8B57)
![OpenCV](https://img.shields.io/badge/OpenCV-Image%20Processing-5C3EE8?logo=opencv&logoColor=white)
![ONNX Runtime](https://img.shields.io/badge/OCR-ONNX%20Runtime-005CED?logo=onnx&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-HTML%20%7C%20CSS%20%7C%20JavaScript-E34F26?logo=html5&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)

## Tổng quan

Velos là ứng dụng ALPR (Automatic License Plate Recognition) kết hợp theo dõi phương tiện. YOLO phát hiện phương tiện và biển số; ByteTrack duy trì ID của phương tiện giữa các frame; OCR đọc ký tự biển số. Kết quả được tổng hợp theo từng track, hiển thị trên giao diện và lưu trong SQLite cùng ảnh/video trên đĩa.

## Tính năng chính

- Phân tích ảnh đơn và hiển thị vị trí xe, biển số cùng kết quả OCR.
- Xử lý video theo job nền, theo dõi tiến độ và phát video đã chú thích.
- Nhận luồng camera/webcam trực tiếp, hiển thị qua MJPEG.
- Theo dõi xe qua nhiều frame bằng ByteTrack và gộp kết quả OCR theo track.
- Chuẩn hóa, kiểm tra định dạng biển số Việt Nam và đánh dấu ký tự có độ tin cậy thấp.
- Ghi nhận phương tiện, lọc/tìm kiếm kết quả, xuất CSV và xem thống kê.

![Kiến trúc ALPR Pipeline](/alpr_pipeline.svg)

## Kiến trúc ứng dụng

```text
Người dùng
    → Giao diện web (HTML, CSS, JavaScript)
    → Backend FastAPI
    → ALPR Pipeline (YOLO, ByteTrack, OCR)
    → Hiển thị kết quả và ghi nhận vào SQLite / media
```

## Công nghệ

| Phần | Công nghệ | Vai trò |
|---|---|---|
| Frontend | HTML, CSS, JavaScript thuần | Giao diện dashboard, tải dữ liệu và hiển thị kết quả |
| Backend | Python, FastAPI, Uvicorn | REST API, điều phối xử lý và phục vụ giao diện/media |
| Phát hiện đối tượng | Ultralytics YOLO | Phát hiện phương tiện và biển số |
| Theo dõi đối tượng | ByteTrack, tích hợp qua Ultralytics | Duy trì track ID phương tiện giữa các frame |
| OCR | fast-plate-ocr | Đọc ký tự trên ảnh crop biển số |
| Databse | SQLite | Lưu records/jobs và file ảnh/video |
| Truyền hình ảnh live | MJPEG qua HTTP | Gửi frame camera đến trình duyệt |

## Cấu trúc thư mục

```text
alpr/
├── alpr/                 # Lõi nhận diện: detector, pipeline, OCR, tracking, hậu xử lý
├── app/                  # Backend FastAPI, quản lý job/live, database và frontend
├── configs/              # Cấu hình model, pipeline và ByteTrack
├── data/                 # Dữ liệu đầu vào, gồm data/test/
├── outputs/              # Kết quả xử lý, gồm outputs/demo/
├── scripts/              # Demo và công cụ dòng lệnh
├── tests/                # Kiểm thử
├── alpr_pipeline.svg     # Sơ đồ kiến trúc pipeline ALPR
├── .gitignore            # Các file/thư mục loại khỏi Git
├── LICENSE               # Giấy phép sử dụng project
├── requirements.txt      # Danh sách package Python
└── README.md             # Tài liệu project
```

Các thư mục môi trường ảo, trọng số model, dữ liệu phụ và notebook fine-tune không hiển thị trong cây thư mục rút gọn. Trọng số model được tham chiếu trong `configs/default.yaml` (mặc định `models/best.pt` và `models/yolo11s.pt`) và cần có tại các đường dẫn tương ứng khi chạy.

## Requirements

- Python 3.10 trở lên (project hiện được phát triển với môi trường Python 3.10).
- Các package trong `requirements.txt`.
- Trọng số detector đúng với đường dẫn cấu hình.
- GPU CUDA là tùy chọn; cấu hình mặc định đặt detector trên thiết bị `0`, OCR chạy CPU. Có thể chỉnh thiết bị trong `configs/default.yaml` theo môi trường.

Các package chính: `ultralytics`, `fast-plate-ocr[onnx]`, `opencv-python`, `numpy`, `pyyaml`, `fastapi`, `uvicorn`, `python-multipart`, `imageio-ffmpeg`.

## Cài đặt môi trường

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Nếu PowerShell chặn kích hoạt môi trường ảo, có thể gọi Python trong `.venv` trực tiếp hoặc điều chỉnh chính sách thực thi theo cấu hình máy.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Chạy ứng dụng

### Demo ảnh

```bash
python -m scripts.demo --source "data\test\test.png" --show
```

Đảm bảo ảnh mẫu tồn tại tại đường dẫn này trước khi chạy. Thư mục `data/test/` hiện không có sẵn file `test.png`. Trên macOS/Linux, dùng đường dẫn tương ứng, ví dụ `data/test/test.png`.

### Chạy ứng dụng web local

```bash
python -m app
```

Sau khi server khởi động, mở `http://127.0.0.1:8000`. Tài liệu API FastAPI có tại `http://127.0.0.1:8000/docs`.

## Kết quả fine-tune YOLOv11

Kết quả đánh giá trên tập validation sau khi fine-tune:

| Class | Images | Instances | Precision (P) | Recall (R) | mAP@0.5 | mAP@0.5:0.95 |
|:-----:|:------:|:--------:|:-------------:|:----------:|:---------:|:--------------:|
| All   | 73     | 94       | 0.983         | 0.926      | 0.970     | 0.736          |
## Kết quả demo

| Ảnh đầu vào | Kết quả nhận diện |
|---|---|
| ![Ảnh input 119.jpg](data/test/119.jpg) | ![Ảnh output 119_out.jpg](outputs/demo/119_out.jpg) |

Đầu vào là video, truy cập link: https://drive.google.com/file/d/1ijC4HblRdBfkGA7W7-r8TuzzjwB1xPb1/view?usp=sharing


## License

This project is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

This project uses [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), which is licensed under AGPL-3.0.

See the [LICENSE](./LICENSE) file for details.
