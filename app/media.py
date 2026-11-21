from __future__ import annotations
import subprocess
from pathlib import Path

import cv2
from fastapi import Request
from fastapi.responses import StreamingResponse

from alpr.visualize import draw_plate, draw_vehicle

COCO_NAMES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def annotate(frame, pipe, results):
    """Vẽ xe (kèm biển số đã gộp, ký tự thấp được tô nổi bật) và khung biển số."""
    warn = pipe.warn_below
    for v in pipe.last_vehicles:
        text, confs = pipe.agg.best_conf(v.track_id)
        draw_vehicle(frame, v.xyxy, v.track_id, plate=text or "",
                     cls_name=COCO_NAMES.get(pipe.track_class(v.track_id), ""),
                     display_id=pipe.display_ids.get(v.track_id), confs=confs, warn_below=warn)
    for r in results:
        draw_plate(frame, r.plate.xyxy, "" if r.vehicle else (r.final_text or ""),
                   confs=r.final_conf, warn_below=warn)
    return frame


def thumb(img, max_side=360):
    h, w = img.shape[:2]
    s = max_side / max(h, w)
    return img if s >= 1 else cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))),
                                         interpolation=cv2.INTER_AREA)


class VideoWriter:
    """Ghi MP4 H.264 (phát được trên trình duyệt) qua ffmpeg của imageio-ffmpeg; không có thì dùng mp4v."""

    def __init__(self, path: Path, fps: float, size: tuple[int, int]):
        self.w, self.h = size
        self.proc = self.cv = None
        self.h264 = False
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            self.proc = subprocess.Popen(
                [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                 "-s", f"{self.w}x{self.h}", "-r", f"{fps:.3f}", "-i", "-", "-an",
                 "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
                stdin=subprocess.PIPE)
            self.h264 = True
        except Exception:
            self.cv = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)

    def write(self, frame):
        if frame.shape[1] != self.w or frame.shape[0] != self.h:
            frame = cv2.resize(frame, (self.w, self.h))
        if self.proc:
            self.proc.stdin.write(frame.tobytes())
        else:
            self.cv.write(frame)

    def close(self):
        if self.proc:
            self.proc.stdin.close()
            self.proc.wait()
        elif self.cv:
            self.cv.release()


def range_response(request: Request, path: Path, media_type="video/mp4"):
    """Phục vụ file có hỗ trợ HTTP Range (cần cho việc tua video)."""
    size = path.stat().st_size
    start, end, status = 0, size - 1, 200
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        s, _, e = rng[6:].split(",")[0].partition("-")
        if s == "":
            start = max(size - int(e), 0)
        else:
            start = int(s)
            end = int(e) if e else size - 1
        end, status = min(end, size - 1), 206

    def gen():
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1)}
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(gen(), status_code=status, media_type=media_type, headers=headers)