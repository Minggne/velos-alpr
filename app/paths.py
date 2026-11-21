from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "app"
MEDIA = DATA / "media"          # ảnh crop, ảnh upload (phục vụ qua /media)
UPLOADS = DATA / "uploads"      # video gốc
OUTPUTS = DATA / "outputs"      # video đã annotate
STATIC = Path(__file__).resolve().parent / "static"
DB_PATH = DATA / "records.db"

for p in (MEDIA / "records", MEDIA / "images", UPLOADS, OUTPUTS, STATIC):
    p.mkdir(parents=True, exist_ok=True)