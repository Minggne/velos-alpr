import random

import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX
WARN_BG = (0, 215, 255)    # nền vàng cho ký tự thấp (BGR)
WARN_FG = (0, 0, 200)      # chữ đỏ đậm
WARN_BOX = (0, 0, 255)     # khung biển đỏ khi có ký tự thấp


def draw_label(img, text, org, color, scale=0.7, thickness=2):
    (tw, th), base = cv2.getTextSize(text, FONT, scale, thickness)
    x, y = org
    y = max(y, th + 8)
    cv2.rectangle(img, (x, y - th - 8), (x + tw + 8, y + base - 2), color, -1)
    cv2.putText(img, text, (x + 4, y - 5), FONT, scale, (255, 255, 255), thickness, cv2.LINE_AA)


def draw_text_conf(img, text, confs=None, org=(0, 0), color=(0, 160, 0), warn_below=None,
                   prefix="", suffix="", scale=0.6, thickness=2):
    """Vẽ nhãn; ký tự có độ tin cậy < warn_below được tô nổi bật, kèm dấu '!' ở cuối."""
    low = set()
    if warn_below is not None and confs and len(confs) == len(text):
        low = {i for i, c in enumerate(confs) if c < warn_below}
    tail = " !" if low else ""
    full = f"{prefix}{text}{suffix}{tail}"
    if not full:
        return

    (tw, th), base = cv2.getTextSize(full, FONT, scale, thickness)
    x, y = int(org[0]), max(int(org[1]), th + 8)
    cv2.rectangle(img, (x, y - th - 8), (x + tw + 8, y + base - 2), color, -1)

    def width(s):
        return cv2.getTextSize(s, FONT, scale, thickness)[0][0] if s else 0

    cx = x + 4

    def put(s, fg=(255, 255, 255)):
        nonlocal cx
        if s:
            cv2.putText(img, s, (cx, y - 5), FONT, scale, fg, thickness, cv2.LINE_AA)
            cx += width(s)

    put(prefix)
    for i, ch in enumerate(text):
        if i in low:
            w = width(ch)
            cv2.rectangle(img, (cx - 1, y - th - 6), (cx + w + 1, y + base - 4), WARN_BG, -1)
            put(ch, WARN_FG)
        else:
            put(ch)
    put(suffix)
    put(tail, WARN_BG)


def id_color(track_id):
    """Mỗi ID một màu cố định để dễ phân biệt."""
    if track_id is None:
        return (200, 120, 0)
    rng = random.Random(track_id * 7919)
    return tuple(rng.randint(40, 180) for _ in range(3))


def draw_plate(img, xyxy, text="", color=(0, 160, 0), confs=None, warn_below=None, suffix=""):
    x1, y1, x2, y2 = xyxy
    low = bool(confs) and warn_below is not None and any(c < warn_below for c in confs)
    box_color = WARN_BOX if low else color
    cv2.rectangle(img, (x1, y1), (x2, y2), box_color, 3 if low else 2)
    if text:
        draw_text_conf(img, text, confs, (x1, y1 - 4), box_color, warn_below, suffix=suffix)


def draw_vehicle(img, xyxy, track_id=None, plate="", cls_name="", display_id=None,
                 confs=None, warn_below=None):
    color = id_color(track_id)
    x1, y1, x2, y2 = xyxy
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
    shown = display_id if display_id is not None else track_id
    prefix = f"{cls_name} #{shown}" if cls_name else f"#{shown}"
    if plate:
        prefix += " | "
    org = (x1, y2 - 4 if y1 < 30 else y1 - 4)
    draw_text_conf(img, plate, confs, org, color, warn_below, prefix=prefix)