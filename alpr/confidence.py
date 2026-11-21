from __future__ import annotations

CHAR_WARN_BELOW = 0.9    # ngưỡng cố định: ký tự có độ tin cậy dưới giá trị này sẽ bị cảnh báo


def mark(text: str, confs: list[float], thr: float = CHAR_WARN_BELOW) -> str:
    """'51F82345' -> '51F[8]2345' (đánh dấu ký tự có độ tin cậy < thr)."""
    if not text or not confs or len(confs) != len(text):
        return text
    return "".join(f"[{ch}]" if c < thr else ch for ch, c in zip(text, confs))


def describe_low(text: str, confs: list[float], thr: float = CHAR_WARN_BELOW) -> str:
    """Mô tả các ký tự thấp: "vị trí 4 '8'=0.52, vị trí 7 '3'=0.61". Rỗng nếu không có."""
    if not text or not confs or len(confs) != len(text):
        return ""
    return ", ".join(f"vị trí {i + 1} '{ch}'={c:.2f}"
                     for i, (ch, c) in enumerate(zip(text, confs)) if c < thr)