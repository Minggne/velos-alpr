from __future__ import annotations
import json
import sqlite3
import threading
from datetime import datetime

from .paths import DB_PATH

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS records(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT, source_type TEXT, source_name TEXT,
  track_id INTEGER, vehicle_no INTEGER, vehicle_class TEXT,
  plate_text TEXT, plate_conf REAL, char_confs TEXT, low_chars TEXT,
  flagged INTEGER DEFAULT 0, reads INTEGER DEFAULT 0,
  first_seen TEXT, last_seen TEXT, video_start REAL, video_end REAL,
  vehicle_img TEXT, plate_img TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_rec_plate ON records(plate_text);
CREATE INDEX IF NOT EXISTS ix_rec_seen ON records(first_seen);
CREATE INDEX IF NOT EXISTS ix_rec_sess ON records(session_id);
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, filename TEXT, status TEXT, progress REAL DEFAULT 0,
  created_at TEXT, started_at TEXT, finished_at TEXT,
  input_path TEXT, output_path TEXT, error TEXT, stats TEXT,
  fps REAL, width INTEGER, height INTEGER, frames INTEGER, h264 INTEGER
);
"""

REC_COLS = ["session_id", "source_type", "source_name", "track_id", "vehicle_no", "vehicle_class",
            "plate_text", "plate_conf", "char_confs", "low_chars", "flagged", "reads",
            "first_seen", "last_seen", "video_start", "video_end", "vehicle_img", "plate_img"]


def now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def _c() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
    return _conn


def q(sql, params=(), one=False):
    with _lock:
        rows = [dict(r) for r in _c().execute(sql, params).fetchall()]
    return (rows[0] if rows else None) if one else rows


def x(sql, params=()):
    with _lock:
        cur = _c().execute(sql, params)
        _c().commit()
        return cur.lastrowid


def init():
    with _lock:
        _c().executescript(SCHEMA)
        _c().commit()


# ---------- records ----------
def insert_record(row: dict) -> int:
    cols = REC_COLS + ["created_at"]
    vals = [row.get(c) for c in REC_COLS] + [now()]
    return x(f"INSERT INTO records({','.join(cols)}) VALUES({','.join(['?'] * len(cols))})", vals)


def upsert_live_record(row: dict) -> bool:
    """Insert a live track once, then refresh its current recognition data."""
    existing = q("SELECT id FROM records WHERE session_id=? AND track_id=? AND source_type='live'",
                 [row["session_id"], row["track_id"]], one=True)
    if existing:
        cols = [c for c in REC_COLS if c not in ("session_id", "track_id")]
        x(f"UPDATE records SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?",
          [row.get(c) for c in cols] + [existing["id"]])
        return False
    insert_record(row)
    return True


def _out(r: dict) -> dict:
    for k in ("char_confs", "low_chars"):
        r[k] = json.loads(r[k]) if r.get(k) else []
    r["vehicle_url"] = f"/media/{r['vehicle_img']}" if r.get("vehicle_img") else None
    r["plate_url"] = f"/media/{r['plate_img']}" if r.get("plate_img") else None
    return r


def _where(f: dict, extra=()):
    c, p = list(extra), []
    if f.get("q"):
        c.append("plate_text LIKE ?")
        p.append("%" + f["q"].upper().replace(" ", "").replace("-", "").replace(".", "") + "%")
    for k in ("source_type", "source_name", "vehicle_class", "session_id"):
        if f.get(k):
            c.append(f"{k} = ?")
            p.append(f[k])
    if f.get("date_from"):
        c.append("first_seen >= ?")
        p.append(f["date_from"])
    if f.get("date_to"):
        c.append("first_seen <= ?")
        p.append(f["date_to"] + (" 23:59:59" if len(f["date_to"]) == 10 else ""))
    if f.get("flagged") is not None:
        c.append("flagged = ?")
        p.append(int(f["flagged"]))
    if f.get("has_plate") is not None:
        c.append("(plate_text IS NOT NULL AND plate_text != '')" if int(f["has_plate"])
                 else "(plate_text IS NULL OR plate_text = '')")
    return (" WHERE " + " AND ".join(c)) if c else "", p


def list_records(f: dict, page=1, size=25) -> dict:
    w, p = _where(f)
    total = q(f"SELECT COUNT(*) n FROM records{w}", p, one=True)["n"]
    rows = q(f"SELECT * FROM records{w} ORDER BY first_seen DESC, id DESC LIMIT ? OFFSET ?",
             p + [size, (page - 1) * size])
    return {"total": total, "page": page, "size": size, "items": [_out(r) for r in rows]}


def all_records(f: dict) -> list[dict]:
    w, p = _where(f)
    return [_out(r) for r in q(f"SELECT * FROM records{w} ORDER BY first_seen DESC, id DESC", p)]


def get_record(rid: int):
    r = q("SELECT * FROM records WHERE id=?", [rid], one=True)
    return _out(r) if r else None


def delete_records(f: dict) -> list[dict]:
    """Xóa theo bộ lọc, trả về các dòng đã xóa (để dọn ảnh)."""
    rows = all_records(f)
    w, p = _where(f)
    x(f"DELETE FROM records{w}", p)
    return rows


# ---------- analytics ----------
def summary(f: dict) -> dict:
    w, p = _where(f)
    return q(f"""SELECT COUNT(*) total,
                 COUNT(DISTINCT NULLIF(plate_text,'')) unique_plates,
                 COALESCE(SUM(CASE WHEN plate_text IS NOT NULL AND plate_text != '' THEN 1 ELSE 0 END),0) with_plate,
                 COALESCE(SUM(flagged),0) flagged FROM records{w}""", p, one=True)


def by_class(f: dict):
    w, p = _where(f)
    return q(f"SELECT COALESCE(vehicle_class,'unknown') label, COUNT(*) n FROM records{w} GROUP BY label ORDER BY n DESC", p)


def by_source(f: dict):
    w, p = _where(f)
    return q(f"SELECT source_name label, source_type, COUNT(*) n FROM records{w} GROUP BY source_name, source_type ORDER BY n DESC", p)


def timeseries(f: dict, bucket="hour"):
    fmt = "%Y-%m-%d %H:00" if bucket == "hour" else "%Y-%m-%d"
    w, p = _where(f)
    return q(f"SELECT strftime(?, first_seen) t, COUNT(*) n, COALESCE(SUM(flagged),0) flagged "
             f"FROM records{w} GROUP BY t ORDER BY t", [fmt] + p)


def by_hour(f: dict):
    w, p = _where(f)
    m = {r["h"]: r["n"] for r in q(f"SELECT strftime('%H', first_seen) h, COUNT(*) n FROM records{w} GROUP BY h", p)}
    return [{"hour": h, "n": m.get(f"{h:02d}", 0)} for h in range(24)]


def top_plates(f: dict, n=10):
    w, p = _where(f, ["plate_text IS NOT NULL", "plate_text != ''"])
    return q(f"SELECT plate_text, COUNT(*) n, MAX(last_seen) last_seen, SUM(flagged) flagged "
             f"FROM records{w} GROUP BY plate_text ORDER BY n DESC, last_seen DESC LIMIT ?", p + [n])


# ---------- jobs ----------
def create_job(jid, filename, input_path):
    x("INSERT INTO jobs(id, filename, status, created_at, input_path) VALUES(?,?,?,?,?)",
      [jid, filename, "queued", now(), input_path])


def update_job(jid, **kw):
    if kw:
        x(f"UPDATE jobs SET {', '.join(f'{k}=?' for k in kw)} WHERE id=?", list(kw.values()) + [jid])


def _job_out(j):
    if j:
        j["stats"] = json.loads(j["stats"]) if j.get("stats") else {}
    return j


def get_job(jid):
    return _job_out(q("SELECT * FROM jobs WHERE id=?", [jid], one=True))


def list_jobs():
    return [_job_out(j) for j in q("SELECT * FROM jobs ORDER BY created_at DESC")]


def delete_job(jid):
    x("DELETE FROM jobs WHERE id=?", [jid])


def job_counts():
    return {r["status"]: r["n"] for r in q("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}


def fail_stale_jobs():
    x("UPDATE jobs SET status='error', error='Bị gián đoạn do tắt server' WHERE status IN ('queued','running')")
