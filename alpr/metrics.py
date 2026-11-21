from __future__ import annotations
from collections import Counter
from difflib import SequenceMatcher

import pandas as pd


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def summarize(df: pd.DataFrame) -> dict:
    total_chars = max(int(df["gt"].str.len().sum()), 1)
    return {
        "n": len(df),
        "exact_acc": float((df["dist"] == 0).mean()),
        "within_1_char": float((df["dist"] <= 1).mean()),
        "cer": float(df["dist"].sum() / total_chars),
    }


def top_confusions(df: pd.DataFrame, k: int = 15) -> list[tuple[tuple[str, str], int]]:
    """Các cặp ký tự hay bị nhầm (đúng -> sai), dùng để quyết định hậu xử lý / fine-tune."""
    c: Counter = Counter()
    for gt, pred in zip(df["gt"], df["pred"]):
        for tag, i1, i2, j1, j2 in SequenceMatcher(None, gt, pred).get_opcodes():
            if tag == "replace" and (i2 - i1) == (j2 - j1):
                c.update(zip(gt[i1:i2], pred[j1:j2]))
    return c.most_common(k)