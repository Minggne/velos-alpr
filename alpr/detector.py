from __future__ import annotations
from collections import defaultdict

import cv2
import numpy as np
from ultralytics import YOLO

from .types import Detection


def _area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def _inter(a, b):
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _grow(b, ratio):
    gx, gy = (b[2] - b[0]) * ratio, (b[3] - b[1]) * ratio
    return (b[0] - gx, b[1] - gy, b[2] + gx, b[3] + gy)


class PlateDetector:
    def __init__(self, weights, imgsz=640, conf=0.4, device=None,
                 low_conf=0.2, merge_gap=0.15, merge_max_growth=4.0,
                 max_upscale=1.0, aspect_range=(0.8, 7.0)):
        self.model = YOLO(weights)
        self.imgsz, self.conf, self.device = imgsz, conf, device
        self.low_conf = min(low_conf, conf)
        self.merge_gap = merge_gap
        self.merge_max_growth = merge_max_growth
        self.max_upscale = max(1.0, max_upscale)
        self.aspect_range = aspect_range

    @classmethod
    def from_config(cls, d: dict) -> "PlateDetector":
        return cls(
            d["weights"], d["imgsz"], d["conf"], d.get("device"),
            low_conf=d.get("low_conf", 0.2),
            merge_gap=d.get("merge_gap", 0.15),
            merge_max_growth=d.get("merge_max_growth", 4.0),
            max_upscale=d.get("max_upscale", 1.0),
        )

    def _predict(self, img: np.ndarray, conf: float) -> list[Detection]:
        h, w = img.shape[:2]
        kw = dict(imgsz=self.imgsz, conf=conf, device=self.device, verbose=False)

        # Ảnh nhỏ hơn imgsz: chỉ phóng tối đa max_upscale lần rồi đặt vào canvas
        if self.imgsz / max(h, w) > self.max_upscale:
            s = self.max_upscale
            nw, nh = max(1, round(w * s)), max(1, round(h * s))
            small = img if s == 1.0 else cv2.resize(img, (nw, nh), interpolation=cv2.INTER_CUBIC)
            canvas = np.full((self.imgsz, self.imgsz, 3), 114, dtype=np.uint8)
            ox, oy = (self.imgsz - nw) // 2, (self.imgsz - nh) // 2
            canvas[oy:oy + nh, ox:ox + nw] = small
            res = self.model.predict(canvas, **kw)[0]

            out = []
            for b, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy()):
                x1, y1 = max(0, (b[0] - ox) / s), max(0, (b[1] - oy) / s)
                x2, y2 = min(w, (b[2] - ox) / s), min(h, (b[3] - oy) / s)
                if x2 > x1 and y2 > y1:
                    out.append(Detection((int(x1), int(y1), int(x2), int(y2)), float(c)))
            return out

        res = self.model.predict(img, **kw)[0]
        return [Detection(tuple(int(v) for v in b), float(c))
                for b, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy())]

    def _merge(self, dets: list[Detection]) -> list[Detection]:
        strong = [d for d in dets if d.conf >= self.conf]
        weak = [d for d in dets if d.conf < self.conf]
        boxes = [d.xyxy for d in strong]
        lo, hi = self.aspect_range

        for w in weak:
            wg = _grow(w.xyxy, self.merge_gap)
            best, best_ov = None, 0
            for i, b in enumerate(boxes):
                ov = _inter(wg, _grow(b, self.merge_gap))
                if ov > best_ov:
                    best, best_ov = i, ov
            if best is None:                     
                continue
            cand = _union(boxes[best], w.xyxy)
            cw, ch = cand[2] - cand[0], cand[3] - cand[1]
            if (_area(cand) <= self.merge_max_growth * _area(strong[best].xyxy)
                    and lo <= cw / max(ch, 1) <= hi):
                boxes[best] = cand

        return [Detection(tuple(int(v) for v in b), d.conf) for b, d in zip(boxes, strong)]

    def detect(self, frame: np.ndarray) -> list[Detection]:
        h, w = frame.shape[:2]
        merged = self._merge(self._predict(frame, self.low_conf))
        return [
            Detection((max(0, d.xyxy[0]), max(0, d.xyxy[1]),
                       min(w, d.xyxy[2]), min(h, d.xyxy[3])), d.conf)
            for d in merged
        ]


class VehicleTracker:
    def __init__(self, weights="yolo11s.pt", classes=(2, 3, 5, 7), conf=0.3,
                 imgsz=960, tracker="bytetrack.yaml", device=None):
        self.model = YOLO(weights)
        self.classes = list(classes)
        self.conf, self.imgsz = conf, imgsz
        self.tracker, self.device = tracker, device

    def update(self, frame: np.ndarray) -> list[Detection]:
        res = self.model.track(
            frame, persist=True, classes=self.classes, conf=self.conf,
            imgsz=self.imgsz, tracker=self.tracker,
            device=self.device, verbose=False,
        )[0]
        if res.boxes is None or res.boxes.id is None:
            return []
        xyxy = res.boxes.xyxy.cpu().numpy()
        confs = res.boxes.conf.cpu().numpy()
        ids = res.boxes.id.cpu().numpy().astype(int)
        cls = res.boxes.cls.cpu().numpy().astype(int)
        return [
            Detection(tuple(int(v) for v in b), float(c), int(i), int(k))
            for b, c, i, k in zip(xyxy, confs, ids, cls)
        ]