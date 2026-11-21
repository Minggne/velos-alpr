from __future__ import annotations
import json
import queue
import threading
import time
import traceback

import cv2

from . import db
from .media import VideoWriter, annotate
from .paths import OUTPUTS
from .recorder import TrackRecorder


class JobManager:
    """Xử lý video lần lượt từng cái ở một luồng nền."""

    def __init__(self, engine):
        self.engine = engine
        self.q: queue.Queue = queue.Queue()
        self._cancel: set[str] = set()
        threading.Thread(target=self._worker, daemon=True).start()

    def submit(self, jid, filename, path):
        db.create_job(jid, filename, str(path))
        self.q.put(jid)

    def cancel(self, jid):
        self._cancel.add(jid)

    def _worker(self):
        while True:
            jid = self.q.get()
            try:
                self._run(jid)
            except Exception as e:
                traceback.print_exc()
                db.update_job(jid, status="error", error=str(e), finished_at=db.now())
            finally:
                self._cancel.discard(jid)

    def _run(self, jid):
        job = db.get_job(jid)
        if not job or jid in self._cancel:
            db.update_job(jid, status="cancelled", finished_at=db.now())
            return

        cap = cv2.VideoCapture(job["input_path"])
        if not cap.isOpened():
            raise RuntimeError("Không mở được video")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        fps = fps if 1 < fps <= 120 else 25.0
        W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        out = OUTPUTS / f"{jid}.mp4"
        writer = VideoWriter(out, fps, (W, H))
        db.update_job(jid, status="running", started_at=db.now(), fps=fps, width=W, height=H,
                      frames=total, h264=int(writer.h264), output_path=str(out))

        pipe = self.engine.new_session()
        rec = TrackRecorder(jid, "video", job["filename"], lost_after_s=None)
        n, cancelled, t0 = 0, False, time.time()
        try:
            while True:
                if jid in self._cancel:
                    cancelled = True
                    break
                ok, frame = cap.read()
                if not ok:
                    break
                with self.engine.lock:
                    results = pipe.process_frame(frame)
                n += 1
                rec.update(frame, pipe, results, (n - 1) / fps)      # trước khi annotate
                writer.write(annotate(frame, pipe, results))
                if n % 10 == 0 and total:
                    db.update_job(jid, progress=min(n / total, 0.99))
        finally:
            cap.release()
            writer.close()

        saved = rec.finalize()
        elapsed = time.time() - t0
        db.update_job(jid, status="cancelled" if cancelled else "done",
                      progress=db.get_job(jid)["progress"] if cancelled else 1.0,
                      finished_at=db.now(),
                      stats=json.dumps({"frames": n, "records": saved, "elapsed_s": round(elapsed, 1),
                                        "proc_fps": round(n / max(elapsed, 1e-6), 1),
                                        "duration_s": round(n / fps, 1)}))