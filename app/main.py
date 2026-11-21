import os
from pathlib import Path

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")   # trước khi import cv2
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)                    # đường dẫn trong config là tương đối so với thư mục gốc project

import csv
import io
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace

import cv2
import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from . import db
from .engine import Engine
from .jobs import JobManager
from .live import LiveManager
from .media import range_response
from .paths import MEDIA, OUTPUTS, STATIC, UPLOADS
from .recorder import save_image_records, save_jpg

state = SimpleNamespace(engine=None, jobs=None, live=None)


@asynccontextmanager
async def lifespan(app):
    db.init()
    db.fail_stale_jobs()
    state.engine = Engine(os.environ.get("ALPR_CONFIG", "configs/default.yaml"))
    state.jobs = JobManager(state.engine)
    state.live = LiveManager(state.engine)
    yield
    state.live.stop()


app = FastAPI(title="ALPR Monitoring", lifespan=lifespan)


def rm_media(rel):
    if rel:
        (MEDIA / rel).unlink(missing_ok=True)


def filters(q: str | None = None, source_type: str | None = None, source_name: str | None = None,
            vehicle_class: str | None = None, session_id: str | None = None,
            date_from: str | None = None, date_to: str | None = None,
            flagged: int | None = None, has_plate: int | None = None) -> dict:
    return {k: v for k, v in locals().items() if v not in (None, "")}


# ---------------- system / dashboard ----------------
@app.get("/api/system")
def system():
    info = state.engine.system_info()
    info["live"] = state.live.status()
    info["jobs"] = db.job_counts()
    return info


@app.get("/api/dashboard")
def dashboard():
    today = datetime.now().strftime("%Y-%m-%d")
    return {"summary": db.summary({}), "today": db.summary({"date_from": today}),
            "recent": db.list_records({}, 1, 8)["items"], "system": system()}


# ---------------- image ----------------
@app.post("/api/image/analyze")
async def image_analyze(file: UploadFile = File(...), save: bool = Form(True)):
    frame = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "Không đọc được ảnh")
    t0 = time.time()
    res = await run_in_threadpool(state.engine.analyze_image, frame)
    res["elapsed_ms"] = round((time.time() - t0) * 1000)
    res["filename"] = file.filename
    res["image_url"] = "/media/" + save_jpg(f"images/{uuid.uuid4().hex[:12]}.jpg", frame)
    res["record_ids"] = (await run_in_threadpool(save_image_records, frame, res, file.filename or "image")) if save else []
    return res


# ---------------- video ----------------
def job_view(j: dict) -> dict:
    j["video_url"] = f"/api/video/jobs/{j['id']}/video" if j["status"] == "done" and j.get("output_path") else None
    j["source_url"] = f"/api/video/jobs/{j['id']}/source"
    return j


@app.post("/api/video/jobs")
async def video_submit(file: UploadFile = File(...)):
    jid = uuid.uuid4().hex[:10]
    dst = UPLOADS / f"{jid}{Path(file.filename or 'video.mp4').suffix.lower() or '.mp4'}"
    with open(dst, "wb") as f:
        await run_in_threadpool(shutil.copyfileobj, file.file, f)
    state.jobs.submit(jid, file.filename or dst.name, dst)
    return job_view(db.get_job(jid))


@app.get("/api/video/jobs")
def video_list():
    return [job_view(j) for j in db.list_jobs()]


@app.get("/api/video/jobs/{jid}")
def video_get(jid: str):
    j = db.get_job(jid)
    if not j:
        raise HTTPException(404, "Không có job này")
    return job_view(j)


@app.post("/api/video/jobs/{jid}/cancel")
def video_cancel(jid: str):
    state.jobs.cancel(jid)
    return {"ok": True}


@app.get("/api/video/jobs/{jid}/video")
def video_file(jid: str, request: Request):
    j = db.get_job(jid)
    if not j or not j.get("output_path") or not Path(j["output_path"]).exists():
        raise HTTPException(404, "Video chưa sẵn sàng")
    return range_response(request, Path(j["output_path"]))


@app.get("/api/video/jobs/{jid}/source")
def video_source(jid: str, request: Request):
    j = db.get_job(jid)
    if not j or not Path(j["input_path"]).exists():
        raise HTTPException(404)
    return range_response(request, Path(j["input_path"]))


@app.delete("/api/video/jobs/{jid}")
def video_delete(jid: str, records: bool = True):
    j = db.get_job(jid)
    if not j:
        raise HTTPException(404)
    state.jobs.cancel(jid)
    for p in (j.get("input_path"), j.get("output_path")):
        if p:
            Path(p).unlink(missing_ok=True)
    if records:
        for r in db.delete_records({"session_id": jid}):
            rm_media(r["vehicle_img"]), rm_media(r["plate_img"])
    db.delete_job(jid)
    return {"ok": True}


# ---------------- live ----------------
class LiveStart(BaseModel):
    source: str                  # "0" (webcam/USB) hoặc URL rtsp://, http://
    name: str | None = None


@app.post("/api/live/start")
def live_start(body: LiveStart):
    try:
        return state.live.start(body.source, body.name)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/live/stop")
def live_stop():
    state.live.stop()
    return state.live.status()


@app.get("/api/live/status")
def live_status(after: int = 0):
    return state.live.status(after)


@app.get("/api/live/stream")
def live_stream():
    s = state.live.session
    if not s or not s.running:
        raise HTTPException(404, "Chưa có luồng live")
    return StreamingResponse(s.mjpeg(), media_type="multipart/x-mixed-replace; boundary=frame")


# ---------------- records ----------------
@app.get("/api/records")
def records_list(f: dict = Depends(filters), page: int = 1, size: int = 25):
    return db.list_records(f, max(page, 1), min(max(size, 1), 200))


@app.get("/api/records/export.csv")
def records_export(f: dict = Depends(filters)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "source_type", "source_name", "vehicle_no", "vehicle_class", "plate_text",
                "plate_conf", "flagged", "reads", "first_seen", "last_seen", "video_start", "video_end"])
    for r in db.all_records(f):
        w.writerow([r["id"], r["source_type"], r["source_name"], r["vehicle_no"], r["vehicle_class"],
                    r["plate_text"] or "", r["plate_conf"] if r["plate_conf"] is not None else "",
                    r["flagged"], r["reads"], r["first_seen"], r["last_seen"],
                    r["video_start"] if r["video_start"] is not None else "",
                    r["video_end"] if r["video_end"] is not None else ""])
    return Response(("\ufeff" + buf.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="vehicle_records.csv"'})


@app.get("/api/records/{rid}")
def records_get(rid: int):
    r = db.get_record(rid)
    if not r:
        raise HTTPException(404)
    return r


@app.delete("/api/records/{rid}")
def records_delete(rid: int):
    r = db.get_record(rid)
    if not r:
        raise HTTPException(404)
    db.x("DELETE FROM records WHERE id=?", [rid])
    rm_media(r["vehicle_img"]), rm_media(r["plate_img"])
    return {"ok": True}


# ---------------- analytics ----------------
@app.get("/api/analytics/summary")
def a_summary(f: dict = Depends(filters)):
    return db.summary(f)


@app.get("/api/analytics/by-class")
def a_class(f: dict = Depends(filters)):
    return db.by_class(f)


@app.get("/api/analytics/by-source")
def a_source(f: dict = Depends(filters)):
    return db.by_source(f)


@app.get("/api/analytics/timeseries")
def a_time(f: dict = Depends(filters), bucket: str = "hour"):
    return db.timeseries(f, "day" if bucket == "day" else "hour")


@app.get("/api/analytics/by-hour")
def a_hour(f: dict = Depends(filters)):
    return db.by_hour(f)


@app.get("/api/analytics/top-plates")
def a_top(f: dict = Depends(filters), n: int = 10):
    return db.top_plates(f, min(max(n, 1), 100))


# ---------------- static ----------------
@app.get("/", include_in_schema=False)
def index():
    p = STATIC / "index.html"
    if p.exists():
        return FileResponse(p)
    return HTMLResponse("<h3>Backend đã chạy.</h3><p>Frontend chưa được thêm. "
                        "Xem API tại <a href='/docs'>/docs</a>.</p>")


app.mount("/media", StaticFiles(directory=MEDIA), name="media")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


