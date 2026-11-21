from __future__ import annotations
import re
from dataclasses import dataclass

_NON_ALNUM = re.compile(r"[^A-Z0-9]")
# 2 số + 1 chữ + (0-2 ký tự chữ/số của series) + 4-5 số
_VN_PLATE = re.compile(r"^\d{2}[A-Z][A-Z0-9]{0,2}\d{4,5}$")

# Chữ hay bị nhầm khi đúng ra là SỐ
TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "J": "1",
            "Z": "2", "S": "5", "G": "6", "T": "7", "B": "8", "A": "4"}
# Số hay bị nhầm khi đúng ra là CHỮ (series)
TO_LETTER = {"0": "D", "8": "B", "5": "S", "2": "Z", "6": "G", "4": "A"}
# Chữ không dùng làm series của biển VN
INVALID_SERIES = {"O": "D", "Q": "D"}
# Ký tự "giữa" (series xe máy): chỉ sửa các chữ không bao giờ là series
MIDDLE_FIX = {"I": "1", "O": "0", "Q": "0"}


def normalize(text: str) -> str:
    text = text.upper().replace("Đ", "D")
    return _NON_ALNUM.sub("", text)


def is_valid_vn(text: str) -> bool:
    return bool(_VN_PLATE.match(text))


@dataclass
class PlateFix:
    text: str          # sau khi sửa
    original: str      # sau normalize, trước khi sửa
    changed: bool
    valid: bool        # đúng định dạng biển VN
    province_ok: bool  # mã tỉnh >= 11


def fix_vn_plate(text: str) -> PlateFix:
    s = normalize(text)
    original = s
    n = len(s)

    if 7 <= n <= 10:
        chars = list(s)
        num_len = 5 if n >= 8 else 4   # biển cũ 4 số, biển mới 5 số

        for i in (0, 1):                                   # mã tỉnh -> số
            chars[i] = TO_DIGIT.get(chars[i], chars[i])

        c = chars[2]                                       # series -> chữ
        if c.isdigit():
            chars[2] = TO_LETTER.get(c, c)
        else:
            chars[2] = INVALID_SERIES.get(c, c)

        for i in range(3, n - num_len):                    # ký tự giữa
            chars[i] = MIDDLE_FIX.get(chars[i], chars[i])

        for i in range(n - num_len, n):                    # số đăng ký -> số
            chars[i] = TO_DIGIT.get(chars[i], chars[i])

        s = "".join(chars)

    province_ok = s[:2].isdigit() and int(s[:2]) >= 11
    return PlateFix(s, original, s != original, is_valid_vn(s), province_ok)