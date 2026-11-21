from __future__ import annotations
from collections import Counter

import numpy as np

from .detector import PlateDetector, VehicleTracker
from .ocr import PlateReader
from .preprocess import crop_with_pad
from .tracking import TrackAggregator
from .types import Detection, PlateResult
from .confidence import CHAR_WARN_BELOW

def _area(d: Detection) -> int:
    x1, y1, x2, y2 = d.xyxy
    return (x2 - x1) * (y2 - y1)


def assign_vehicle(plate: Detection, vehicles: list[Detection]) -> Detection | None:
    """Gán biển số cho xe nhỏ nhất chứa tâm biển số."""
    x1, y1, x2, y2 = plate.xyxy
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    cands = [v for v in vehicles
             if v.xyxy[0] <= cx <= v.xyxy[2] and v.xyxy[1] <= cy <= v.xyxy[3]]
    return min(cands, key=_area) if cands else None


class ALPRPipeline:
    def __init__(self, cfg: dict, plate_detector=None, reader=None):
        d, v, p = cfg["detector"], cfg["vehicle_detector"], cfg["pipeline"]
        self.plate_detector = plate_detector or PlateDetector.from_config(d)
        self.vehicle_tracker = VehicleTracker(
            v["weights"], v["classes"], v["conf"], v["imgsz"], v["tracker"], v.get("device"))
        self.reader = reader or PlateReader.from_config(cfg)
        self.agg = TrackAggregator()

        self.pad_ratio = cfg["preprocess"]["pad_ratio"]
        self.min_plate_width = p["min_plate_width"]
        self.max_ocr_per_track = p["max_ocr_per_track"]
        self.min_track_hits = p.get("min_track_hits", 5)
        self.warn_below = CHAR_WARN_BELOW   # ngưỡng cảnh báo ký tự

        self.frame_idx = 0
        self.track_stats: dict[int, dict] = {}   # id gốc -> hits, first, last, cls_votes
        self.display_ids: dict[int, int] = {}    # id gốc -> số hiển thị 1, 2, 3...
        self.last_vehicles: list[Detection] = [] # xe đã xác nhận ở frame hiện tại

    def track_class(self, tid: int):
        """Class của xe theo đa số phiếu của cả track."""
        votes = self.track_stats[tid]["cls_votes"]
        return votes.most_common(1)[0][0] if votes else None

    def process_frame(self, frame: np.ndarray) -> list[PlateResult]:
        self.frame_idx += 1

        # 1) Tracking xe
        all_vehicles = self.vehicle_tracker.update(frame)
        for v in all_vehicles:
            s = self.track_stats.setdefault(v.track_id, {
                "hits": 0, "first": self.frame_idx,
                "last": self.frame_idx, "cls_votes": Counter()})
            s["hits"] += 1
            s["last"] = self.frame_idx
            s["cls_votes"][v.cls] += 1

        vehicles = [v for v in all_vehicles
                    if self.track_stats[v.track_id]["hits"] >= self.min_track_hits]
        for v in vehicles:
            if v.track_id not in self.display_ids:
                self.display_ids[v.track_id] = len(self.display_ids) + 1
        self.last_vehicles = vehicles

        # 2) Detect biển số + OCR
        plates = self.plate_detector.detect(frame)
        results: list[PlateResult] = []
        for plate in plates:
            vehicle = assign_vehicle(plate, vehicles)
            tid = vehicle.track_id if vehicle else None
            width = plate.xyxy[2] - plate.xyxy[0]

            enough = tid is not None and self.agg.votes(tid) >= self.max_ocr_per_track
            if enough or width < self.min_plate_width:
                final, fconf = self.agg.best_conf(tid) if tid is not None else (None, [])
                results.append(PlateResult(plate, vehicle, None, final, fconf))
                continue

            crop = crop_with_pad(frame, plate.xyxy, self.pad_ratio)
            ocr = self.reader.read(crop)
            if tid is not None:
                self.agg.add(tid, ocr.text, ocr.score, ocr.valid, ocr.char_probs)
                final, fconf = self.agg.best_conf(tid)
            else:
                final, fconf = (ocr.text or None), ocr.char_probs
            results.append(PlateResult(plate, vehicle, ocr, final, fconf))
        return results