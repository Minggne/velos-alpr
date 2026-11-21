from __future__ import annotations
import collections
import os
import threading
import time
import uuid
from datetime import datetime

import cv2

from .media import annotate
from .recorder import TrackRecorder


def open_capture(source):
    if isinstance(source, str) and source.strip().isdigit():
        source = int(source)
    if isinstance(source, int):
        cap = cv2.VideoCapture(source, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(source)
    else:
        cap = cv2.VideoCapture(source)           # rtsp/http: ép TCP bằng biến môi trường đặt ở main.py
    try:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass
    return cap


class LiveSession:
    def __init__(self, engine, source, name):
        self.engine, self.source, self.name = engine, source, name or str(source)
        self.running, self.error = False, None
        self.cap = None
        self._raw, self._raw_lock = None, threading.Lock()
        self.jpeg, self.frame_id = None, 0
        self.fps = self.latency_ms = 0.0
        self.frames = self.in_view = 0
        self.events = collections.deque(maxlen=200)
        self._eid = 0
        self.started_at = None
        self.session_id = uuid.uuid4().hex[:8]

    def _push(self, ev):
        self._eid += 1
        ev.update(id=self._eid, time=datetime.now().strftime("%H:%M:%S"))
        self.events.append(ev)

    def start(self):
        self.cap = open_capture(self.source)
        if not self.cap.isOpened():
            raise ValueError(f"Không mở được nguồn: {self.source}")
        self.running, self.started_at = True, datetime.now()
        threading.Thread(target=self._grab, daemon=True).start()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _grab(self):
        seq, fails = 0, 0
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                fails += 1
                if fails > 5:
                    self.error, self.running = "Mất kết nối camera", False
                    return
                time.sleep(1.0)
                self.cap.release()
                self.cap = open_capture(self.source)
                continue
            fails, seq = 0, seq + 1
            with self._raw_lock:
                self._raw = (frame, time.time(), seq)

    def _loop(self):
        pipe = self.engine.new_session()
        rec = TrackRecorder(self.session_id, "live", self.name, lost_after_s=3.0, on_event=self._push)
        t_start, last_seq, prev = time.time(), -1, None
        try:
            while self.running:
                with self._raw_lock:
                    item = self._raw
                if item is None or item[2] == last_seq:
                    time.sleep(0.004)
                    continue
                frame, ts, last_seq = item

                with self.engine.lock:
                    results = pipe.process_frame(frame)
                rec.update(frame, pipe, results, time.time() - t_start)     # trước khi annotate
                annotate(frame, pipe, results)
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    continue

                now = time.time()
                if prev:
                    inst = 1.0 / max(now - prev, 1e-6)
                    self.fps = inst if self.fps == 0 else 0.9 * self.fps + 0.1 * inst
                prev = now
                self.latency_ms = (now - ts) * 1000
                self.frames += 1
                self.in_view = len(pipe.last_vehicles)
                self.jpeg = buf.tobytes()
                self.frame_id += 1
        finally:
            self.running = False
            if self.cap:
                self.cap.release()
            rec.finalize()

    def stop(self):
        self.running = False
        if getattr(self, "_thread", None):
            self._thread.join(timeout=5)

    def mjpeg(self):
        last = -1
        while self.running:
            if self.jpeg is None or self.frame_id == last:
                time.sleep(0.02)
                continue
            last, data = self.frame_id, self.jpeg
            yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                   + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")

    def status(self, after=0):
        return {"running": self.running, "source": str(self.source), "name": self.name,
                "fps": round(self.fps, 1), "latency_ms": round(self.latency_ms),
                "frames": self.frames, "in_view": self.in_view, "error": self.error,
                "started_at": self.started_at.isoformat(timespec="seconds") if self.started_at else None,
                "events": [e for e in self.events if e["id"] > after][-50:], "last_event_id": self._eid}


class LiveManager:
    def __init__(self, engine):
        self.engine, self.session = engine, None

    def start(self, source, name=None):
        if self.session and self.session.running:
            raise RuntimeError("Đang có một luồng live chạy, hãy dừng trước")
        s = LiveSession(self.engine, source, name)
        s.start()                       # ValueError nếu không mở được nguồn
        self.session = s
        return s.status()

    def stop(self):
        if self.session:
            self.session.stop()

    def status(self, after=0):
        return self.session.status(after) if self.session else {"running": False, "events": [], "last_event_id": 0}