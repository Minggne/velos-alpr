from __future__ import annotations
import threading
from datetime import datetime

from ultralytics import YOLO

from alpr.config import load_config
from alpr.confidence import CHAR_WARN_BELOW
from alpr.detector import PlateDetector      # torch nạp trước
from alpr.ocr import PlateReader             # rồi tới onnxruntime
from alpr.pipeline import ALPRPipeline, assign_vehicle
from alpr.preprocess import crop_with_pad
from alpr.types import Detection

from .media import COCO_NAMES


class Engine:
    def __init__(self, config_path: str):
        self.cfg = load_config(config_path)
        self.lock = threading.RLock()        # mọi suy luận đi qua khóa này
        self.plate_detector = PlateDetector.from_config(self.cfg["detector"])
        self.reader = PlateReader.from_config(self.cfg)
        self.vehicle_model = YOLO(self.cfg["vehicle_detector"]["weights"])   # dùng cho ảnh đơn (không tracking)
        self.started = datetime.now()

    def new_session(self) -> ALPRPipeline:
        """Pipeline riêng (tracker riêng) cho mỗi video/camera, dùng chung detector biển số và OCR."""
        return ALPRPipeline(self.cfg, self.plate_detector, self.reader)

    def analyze_image(self, frame) -> dict:
        v = self.cfg["vehicle_detector"]
        min_w = self.cfg["pipeline"]["min_plate_width"]
        pad = self.cfg["preprocess"]["pad_ratio"]
        H, W = frame.shape[:2]

        with self.lock:
            r = self.vehicle_model.predict(frame, classes=list(v["classes"]), conf=v["conf"],
                                           imgsz=v["imgsz"], device=v.get("device"), verbose=False)[0]
            plates = self.plate_detector.detect(frame)
            reads = []
            for pl in plates:
                crop = crop_with_pad(frame, pl.xyxy, pad)
                ok = crop.size > 0 and (pl.xyxy[2] - pl.xyxy[0]) >= min_w
                reads.append(self.reader.read(crop) if ok else None)

        vehicles = [Detection(tuple(int(t) for t in b), float(c), None, int(k))
                    for b, c, k in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(),
                                       r.boxes.cls.cpu().numpy())]
        out_v = [{"idx": i, "cls": COCO_NAMES.get(d.cls, str(d.cls)), "conf": round(d.conf, 3),
                  "bbox": list(d.xyxy)} for i, d in enumerate(vehicles)]

        out_p = []
        for i, (pl, ocr) in enumerate(zip(plates, reads)):
            veh = assign_vehicle(pl, vehicles)
            vidx = next((k for k, d in enumerate(vehicles) if d is veh), None) if veh else None
            confs = [round(float(c), 3) for c in ocr.char_probs] if ocr else []
            out_p.append({
                "idx": i, "bbox": list(pl.xyxy), "det_conf": round(pl.conf, 3), "vehicle_idx": vidx,
                "text": ocr.text if ocr else None, "raw": ocr.raw_text if ocr else None,
                "score": round(ocr.score, 3) if ocr else None, "valid": ocr.valid if ocr else None,
                "char_confs": confs, "low": [j for j, c in enumerate(confs) if c < CHAR_WARN_BELOW],
            })
        return {"width": W, "height": H, "vehicles": out_v, "plates": out_p}

    def system_info(self) -> dict:
        import torch
        cfg = self.cfg
        return {
            "ready": True,
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "models": {"plate_detector": str(cfg["detector"]["weights"]).replace("\\", "/").split("/")[-1],
                       "vehicle_detector": cfg["vehicle_detector"]["weights"],
                       "ocr": cfg["ocr"].get("model", "cct-xs-v2-global-model")},
            "char_warn_below": CHAR_WARN_BELOW,
            "uptime_s": int((datetime.now() - self.started).total_seconds()),
        }