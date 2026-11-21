from __future__ import annotations

import cv2
import numpy as np
from fast_plate_ocr import LicensePlateRecognizer

from .postprocess import fix_vn_plate, is_valid_vn, normalize
from .types import OCRResult


class PlateReader:
    """Nhận dạng biển số bằng fast-plate-ocr (ONNX). Đọc nguyên ảnh biển, không tách dòng."""

    def __init__(self, model="cct-xs-v2-global-model", device="cpu", vn_fix=True):
        try:
            self.model = LicensePlateRecognizer(model, device=device)
        except TypeError:                      # phiên bản không có tham số device
            self.model = LicensePlateRecognizer(model)
        self.vn_fix = vn_fix

    @classmethod
    def from_config(cls, cfg: dict) -> "PlateReader":
        o = cfg["ocr"]
        vn_fix = o.get("vn_fix", True)
        if not isinstance(vn_fix, bool):
            raise ValueError(f"ocr.vn_fix phải là true hoặc false, nhận được: {vn_fix!r}")
        return cls(model=o.get("model", "cct-xs-v2-global-model"),
                   device=o.get("device", "cpu"), vn_fix=vn_fix)

    @staticmethod
    def _align(raw: str, probs) -> tuple[str, list[float]]:
        """Chuẩn hóa `raw` và giữ xác suất đúng vị trí của các ký tự còn lại."""
        arr = None if probs is None else np.asarray(probs, dtype=float).ravel()
        if arr is None or len(arr) < len(raw):
            return normalize(raw), []              # không có xác suất => không cảnh báo được
        chars, confs = [], []
        for i, ch in enumerate(raw):
            n = normalize(ch)                      # '' nếu ký tự bị bỏ (đệm, ký hiệu)
            if n:
                chars.append(n)
                confs.append(float(arr[i]))
        return "".join(chars), confs

    def read(self, crop: np.ndarray) -> OCRResult:
        if crop is None or crop.size == 0:
            return OCRResult("", "", 0.0)

        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)     # thư viện nhận mảng RGB
        pred = self.model.run([rgb], return_confidence=True)[0]

        raw = str(getattr(pred, "plate", pred))
        norm, confs = self._align(raw, getattr(pred, "char_probs", None))
        score = float(np.mean(confs)) if confs else 0.0

        if self.vn_fix:
            fix = fix_vn_plate(norm)
            text, valid = fix.text, fix.valid
            if len(text) == len(norm) and confs:
                # ký tự bị luật sửa: xác suất của model là cho ký tự cũ => coi như không chắc chắn
                confs = [0.0 if a != b else c for a, b, c in zip(norm, text, confs)]
        else:
            text, valid = norm, is_valid_vn(norm)

        if len(confs) != len(text):
            confs = []
        return OCRResult(text, raw, score, norm_text=norm, valid=valid, char_probs=confs)