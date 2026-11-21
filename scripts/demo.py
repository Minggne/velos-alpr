"""Demo ALPR.
  - Ảnh / thư mục ảnh: detect biển số + OCR từng ảnh
  - Video / webcam   : track xe, detect biển số, OCR, gộp kết quả theo xe
Ký tự có độ tin cậy thấp được tô nổi bật (nền vàng), khung biển chuyển đỏ.
"""
import argparse
import time
from pathlib import Path

import cv2

from alpr.confidence import CHAR_WARN_BELOW, describe_low, mark
from alpr.config import load_config
from alpr.visualize import draw_plate, draw_vehicle

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VID_EXT = {".mp4", ".avi", ".mov", ".mkv", ".flv", ".wmv"}
COCO_NAMES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def run_images(cfg, paths, out_dir, show, save_crops):
    # import detector (torch) trước ocr (onnxruntime)
    from alpr.detector import PlateDetector
    from alpr.ocr import PlateReader
    from alpr.preprocess import crop_with_pad

    detector = PlateDetector.from_config(cfg["detector"])
    reader = PlateReader.from_config(cfg)
    pad = cfg["preprocess"]["pad_ratio"]
    min_w = cfg["pipeline"]["min_plate_width"]
    warn = CHAR_WARN_BELOW

    out_dir.mkdir(parents=True, exist_ok=True)
    if save_crops:
        (out_dir / "crops").mkdir(exist_ok=True)

    for p in paths:
        img = cv2.imread(str(p))
        if img is None:
            print(f"Bỏ qua (không đọc được): {p}")
            continue

        plates = detector.detect(img)
        print(f"\n{p.name}: {len(plates)} biển số")

        for i, pl in enumerate(plates):
            crop = crop_with_pad(img, pl.xyxy, pad)
            width = pl.xyxy[2] - pl.xyxy[0]
            if crop.size == 0 or width < min_w:
                draw_plate(img, pl.xyxy, "")
                print(f"  #{i}: biển quá nhỏ ({width}px), bỏ qua OCR")
                continue

            res = reader.read(crop)
            draw_plate(img, pl.xyxy, res.text, confs=res.char_probs, warn_below=warn,
                       suffix=f" ({res.score:.2f})")
            print(f"  #{i}: text={res.text!r}  đánh dấu={mark(res.text, res.char_probs, warn)!r}  "
                  f"score={res.score:.2f}  valid={res.valid}  raw={res.raw_text!r}  "
                  f"det_conf={pl.conf:.2f}")
            low = describe_low(res.text, res.char_probs, warn)
            if low:
                print(f"      CẢNH BÁO ký tự thấp (< {warn}): {low}")
            if save_crops:
                cv2.imwrite(str(out_dir / "crops" / f"{p.stem}_{i}.jpg"), crop)

        cv2.imwrite(str(out_dir / f"{p.stem}_out.jpg"), img)
        if show:
            cv2.imshow("ALPR demo (phim bat ky: ke tiep, q: thoat)", img)
            if cv2.waitKey(0) & 0xFF == ord("q"):
                break

    cv2.destroyAllWindows()
    print(f"\nKết quả đã lưu tại: {out_dir}")


def run_video(cfg, source, out_dir, show):
    from alpr.pipeline import ALPRPipeline

    pipe = ALPRPipeline(cfg)
    warn = pipe.warn_below
    is_cam = source.isdigit()
    cap = cv2.VideoCapture(int(source) if is_cam else source)
    if not cap.isOpened():
        raise SystemExit(f"Không mở được nguồn: {source}")

    fps_in = cap.get(cv2.CAP_PROP_FPS) or 25
    size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / ("webcam_out.mp4" if is_cam else f"{Path(source).stem}_out.mp4")
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps_in, size)

    n, t0 = 0, time.time()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            results = pipe.process_frame(frame)

            # vẽ tất cả xe đã xác nhận, kèm biển số đã gộp theo track (ký tự thấp được tô nổi bật)
            for v in pipe.last_vehicles:
                text, confs = pipe.agg.best_conf(v.track_id)
                draw_vehicle(
                    frame, v.xyxy, v.track_id,
                    plate=text or "",
                    cls_name=COCO_NAMES.get(pipe.track_class(v.track_id), ""),
                    display_id=pipe.display_ids.get(v.track_id),
                    confs=confs, warn_below=warn,
                )

            # khung biển số (đỏ nếu có ký tự thấp); biển chưa gán cho xe nào thì hiện text trực tiếp
            for r in results:
                draw_plate(frame, r.plate.xyxy, "" if r.vehicle else (r.final_text or ""),
                           confs=r.final_conf, warn_below=warn)

            n += 1
            fps = n / max(time.time() - t0, 1e-6)
            cv2.putText(frame, f"{fps:.1f} FPS", (10, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2, cv2.LINE_AA)
            writer.write(frame)

            if show:
                cv2.imshow("ALPR demo (q: thoat)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        writer.release()
        cv2.destroyAllWindows()

    total_time = max(time.time() - t0, 1e-6)
    print(f"\nĐã xử lý {n} frame, {n / total_time:.1f} FPS trung bình")
    print(f"Video kết quả: {out_path}\n")

    confirmed = {t: s for t, s in pipe.track_stats.items() if s["hits"] >= pipe.min_track_hits}
    print(f"Tổng ID đã tạo: {len(pipe.track_stats)} | "
          f"ID tồn tại >= {pipe.min_track_hits} frame: {len(confirmed)}")
    print(f"Ngưỡng cảnh báo ký tự: {warn} (ký tự thấp nằm trong [ ])\n")
    print(f"{'Xe':<5}{'ID gốc':<8}{'Loại':<12}{'Số frame':<10}{'Frame':<14}"
          f"{'Biển số':<16}{'Lần đọc':<9}{'Cảnh báo'}")

    flagged = 0
    for tid, s in sorted(confirmed.items(), key=lambda kv: pipe.display_ids.get(kv[0], 0)):
        text, confs = pipe.agg.best_conf(tid)
        low = describe_low(text or "", confs, warn)
        flagged += bool(low)
        print(f"{pipe.display_ids.get(tid, '-'):<5}{tid:<8}"
              f"{COCO_NAMES.get(pipe.track_class(tid), '?'):<12}{s['hits']:<10}"
              f"{str(s['first']) + '-' + str(s['last']):<14}"
              f"{(mark(text, confs, warn) if text else '-'):<16}{pipe.agg.votes(tid):<9}{low}")
    print(f"\n{flagged}/{len(confirmed)} xe có ký tự cần kiểm tra lại")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--source", required=True,
                    help="ảnh | thư mục ảnh | video | số webcam (ví dụ 0)")
    ap.add_argument("--out-dir", default="outputs/demo")
    ap.add_argument("--show", action="store_true", help="hiện cửa sổ xem trực tiếp")
    ap.add_argument("--save-crops", action="store_true", help="lưu crop biển số (chế độ ảnh)")
    ap.add_argument("--limit", type=int, default=20, help="số ảnh tối đa khi đưa vào thư mục")
    ap.add_argument("--conf", type=float, default=None, help="ghi đè ngưỡng detect biển số")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.conf is not None:
        cfg["detector"]["conf"] = args.conf
    out_dir = Path(args.out_dir)
    src = args.source

    if src.isdigit() or Path(src).suffix.lower() in VID_EXT:
        run_video(cfg, src, out_dir, args.show)
    elif Path(src).is_dir():
        paths = sorted(p for p in Path(src).iterdir() if p.suffix.lower() in IMG_EXT)[: args.limit]
        run_images(cfg, paths, out_dir, args.show, args.save_crops)
    elif Path(src).suffix.lower() in IMG_EXT:
        run_images(cfg, [Path(src)], out_dir, args.show, args.save_crops)
    else:
        raise SystemExit(f"Không nhận dạng được nguồn: {src}")


if __name__ == "__main__":
    main()