from __future__ import annotations
import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta

import cv2

from alpr.confidence import CHAR_WARN_BELOW
from alpr.preprocess import crop_with_pad

from . import db
from .media import COCO_NAMES, thumb
from .paths import MEDIA


def fmt_time(dt: datetime) -> str:
    return dt.isoformat(sep=" ", timespec="seconds")


def save_jpg(rel: str, img) -> str:
    p = MEDIA / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return rel


def build_row(*, session_id, source_type, source_name, track_id, vehicle_no, vehicle_class,
              text, confs, reads, first_seen, last_seen, vstart, vend, vimg, pimg) -> dict:
    confs = list(confs or [])
    aligned = bool(text) and len(confs) == len(text)
    low = [i for i, c in enumerate(confs) if c < CHAR_WARN_BELOW] if aligned else []
    return dict(session_id=session_id, source_type=source_type, source_name=source_name,
                track_id=track_id, vehicle_no=vehicle_no, vehicle_class=vehicle_class,
                plate_text=text or None, plate_conf=(sum(confs) / len(confs)) if aligned else None,
                char_confs=json.dumps([round(c, 3) for c in confs]) if aligned else "[]",
                low_chars=json.dumps(low), flagged=int(bool(low)), reads=reads,
                first_seen=first_seen, last_seen=last_seen, video_start=vstart, video_end=vend,
                vehicle_img=vimg, plate_img=pimg)


class TrackRecorder:
    """Theo dõi từng xe trong một phiên, giữ ảnh đẹp nhất và ghi vào DB khi xe biến mất / kết thúc phiên.

    lost_after_s=None: chỉ ghi khi finalize() (dùng cho video).
    Phải gọi update() TRƯỚC khi vẽ annotate lên frame.
    """

    def __init__(self, session_id, source_type, source_name, lost_after_s=None, on_event=None):
        self.sid, self.stype, self.sname = session_id, source_type, source_name
        self.lost_after, self.on_event = lost_after_s, on_event
        self.start = datetime.now()
        self.tracks: dict[int, dict] = {}
        self.saved = 0

    def _emit(self, ev):
        if self.on_event:
            self.on_event(ev)

    def update(self, frame, pipe, results, t: float):
        for v in pipe.last_vehicles:
            tid = v.track_id
            x1, y1, x2, y2 = v.xyxy
            area = max(0, x2 - x1) * max(0, y2 - y1)
            r = self.tracks.get(tid)
            if r is None:
                r = self.tracks[tid] = dict(tid=tid, vno=pipe.display_ids.get(tid), first_t=t,
                                            best_area=0, vimg=None, pimg=None, best_pa=0.0,
                                            text=None, confs=[], reads=0, emitted=None, emit_t=-99.0)
                self._emit({"type": "vehicle", "vehicle_no": r["vno"],
                            "cls": COCO_NAMES.get(pipe.track_class(tid), "?")})
            r["last_t"], r["cls"] = t, pipe.track_class(tid)

            if area > 0 and area > r["best_area"] * 1.15:       # giữ ảnh xe lớn nhất
                c = frame[max(0, y1):y2, max(0, x1):x2]
                if c.size:
                    r["vimg"], r["best_area"] = thumb(c.copy()), area

            text, confs = pipe.agg.best_conf(tid)
            r["text"], r["confs"], r["reads"] = text, confs, pipe.agg.votes(tid)
            if text and text != r["emitted"] and r["reads"] >= 2 and t - r["emit_t"] >= 1.5:
                low = len(confs) == len(text) and any(c < CHAR_WARN_BELOW for c in confs)
                self._emit({"type": "plate", "vehicle_no": r["vno"], "plate": text, "flagged": bool(low),
                            "cls": COCO_NAMES.get(r["cls"], "?")})
                r["emitted"], r["emit_t"] = text, t

        for res in results:                                      # giữ ảnh biển số tốt nhất
            r = self.tracks.get(res.vehicle.track_id) if res.vehicle else None
            if r is None:
                continue
            px1, py1, px2, py2 = res.plate.xyxy
            pa = (px2 - px1) * (py2 - py1) * res.plate.conf
            if pa > r["best_pa"] * 1.1:
                c = crop_with_pad(frame, res.plate.xyxy, 0.08)
                if c.size:
                    r["pimg"], r["best_pa"] = c.copy(), pa

        if self.lost_after is not None:
            for tid in [k for k, r in self.tracks.items() if t - r["last_t"] > self.lost_after]:
                self._flush(self.tracks.pop(tid))
            for r in self.tracks.values():
                if t - r.get("persist_t", -1e9) >= 1.0:
                    self._flush(r)
                    r["persist_t"] = t

    def _flush(self, r) -> int:
        base = f"records/{self.sid}_{r['tid']}"
        vimg = save_jpg(base + "_v.jpg", r["vimg"]) if r["vimg"] is not None else None
        pimg = save_jpg(base + "_p.jpg", r["pimg"]) if r["pimg"] is not None else None
        row = build_row(session_id=self.sid, source_type=self.stype, source_name=self.sname,
                        track_id=r["tid"], vehicle_no=r["vno"],
                        vehicle_class=COCO_NAMES.get(r["cls"], "unknown"),
                        text=r["text"], confs=r["confs"], reads=r["reads"],
                        first_seen=fmt_time(self.start + timedelta(seconds=r["first_t"])),
                        last_seen=fmt_time(self.start + timedelta(seconds=r["last_t"])),
                        vstart=round(r["first_t"], 2), vend=round(r["last_t"], 2),
                        vimg=vimg, pimg=pimg)
        if self.lost_after is not None:
            created = db.upsert_live_record(row)
            if created:
                self.saved += 1
            return 1 if created else 0
        self.saved += 1
        return db.insert_record(row)

    def finalize(self) -> int:
        for r in list(self.tracks.values()):
            self._flush(r)
        self.tracks.clear()
        return self.saved


def save_image_records(frame, analysis: dict, source_name: str) -> list[int]:
    """Lưu kết quả phân tích ảnh: mỗi xe một dòng (kèm biển số nếu có), biển không gán được cho xe cũng được lưu."""
    sid, now = uuid.uuid4().hex[:8], fmt_time(datetime.now())
    by_v = defaultdict(list)
    for p in analysis["plates"]:
        by_v[p["vehicle_idx"]].append(p)

    def plate_crop(p):
        c = crop_with_pad(frame, tuple(p["bbox"]), 0.08)
        return c.copy() if c.size else None

    ids, n = [], 0

    def add(veh, p):
        nonlocal n
        n += 1
        vimg = pimg = None
        if veh:
            x1, y1, x2, y2 = veh["bbox"]
            c = frame[max(0, y1):y2, max(0, x1):x2]
            if c.size:
                vimg = save_jpg(f"records/{sid}_{n}_v.jpg", thumb(c.copy()))
        if p:
            pc = plate_crop(p)
            if pc is not None:
                pimg = save_jpg(f"records/{sid}_{n}_p.jpg", pc)
        row = build_row(session_id=sid, source_type="image", source_name=source_name, track_id=None,
                        vehicle_no=n, vehicle_class=veh["cls"] if veh else "unknown",
                        text=p["text"] if p else None, confs=p["char_confs"] if p else [],
                        reads=1, first_seen=now, last_seen=now, vstart=None, vend=None,
                        vimg=vimg, pimg=pimg)
        ids.append(db.insert_record(row))

    for v in analysis["vehicles"]:
        ps = by_v.get(v["idx"], [])
        add(v, max(ps, key=lambda q: q["det_conf"]) if ps else None)
    for p in by_v.get(None, []):
        add(None, p)
    return ids
