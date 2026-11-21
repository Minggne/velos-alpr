from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Detection:
    xyxy: tuple[int, int, int, int]
    conf: float
    track_id: int | None = None
    cls: int | None = None


@dataclass
class OCRResult:
    text: str                  # sau chuẩn hóa + (tùy chọn) sửa theo luật biển VN
    raw_text: str              # text gốc từ model
    score: float               # trung bình xác suất ký tự
    norm_text: str = ""        # sau chuẩn hóa, trước khi sửa
    valid: bool = False        # đúng định dạng biển VN
    char_probs: list[float] = field(default_factory=list)   # xác suất từng ký tự của `text`


@dataclass
class PlateResult:
    plate: Detection
    vehicle: Detection | None
    ocr: OCRResult | None
    final_text: str | None     # kết quả đã gộp theo track
    final_conf: list[float] = field(default_factory=list)   # độ tin cậy từng ký tự của final_text