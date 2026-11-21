import warnings

import yaml

KNOWN_KEYS = {
    "detector": {"weights", "imgsz", "conf", "device", "low_conf",
                 "merge_gap", "merge_max_growth", "max_upscale"},
    "vehicle_detector": {"weights", "classes", "conf", "imgsz", "tracker", "device"},
    "ocr": {"model", "device", "vn_fix"},
    "preprocess": {"pad_ratio"},
    "pipeline": {"min_plate_width", "max_ocr_per_track", "min_track_hits"},
}


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    for section in cfg:
        if section not in KNOWN_KEYS:
            warnings.warn(f"[config] mục lạ bị bỏ qua: '{section}'")
    for section, known in KNOWN_KEYS.items():
        for key in (cfg.get(section) or {}):
            if key not in known:
                warnings.warn(f"[config] khóa '{key}' trong mục '{section}' không được code dùng")
    return cfg