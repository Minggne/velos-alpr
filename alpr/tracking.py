from __future__ import annotations
from collections import defaultdict

INVALID_WEIGHT = 0.3     # kết quả sai định dạng VN chỉ có 30% trọng số
MIN_WEIGHT = 0.01        # tránh trọng số 0 làm hỏng voting


class TrackAggregator:
    """Gộp kết quả OCR nhiều frame của cùng một xe: voting theo ký tự, kèm độ tin cậy từng ký tự."""

    def __init__(self):
        self._obs: dict[int, list[tuple[str, float, list[float] | None]]] = defaultdict(list)

    def add(self, track_id: int, text: str, score: float, valid: bool = True,
            char_probs: list[float] | None = None):
        if not text:
            return
        weight = max(score, MIN_WEIGHT) * (1.0 if valid else INVALID_WEIGHT)
        probs = list(char_probs) if char_probs and len(char_probs) == len(text) else None
        self._obs[track_id].append((text, weight, probs))

    def votes(self, track_id: int) -> int:
        return len(self._obs.get(track_id, []))

    def best_conf(self, track_id: int) -> tuple[str | None, list[float]]:
        """(biển số, độ tin cậy từng ký tự).

        Độ tin cậy của một ký tự = xác suất CAO NHẤT trong các lần đọc ra đúng ký tự đó.
        Đã có một lần đọc chắc chắn thì không cảnh báo, dù các lần đọc khác thấp.
        Độ tin cậy rỗng nếu không có dữ liệu xác suất.
        """
        obs = self._obs.get(track_id)
        if not obs:
            return None, []

        by_len: dict[int, float] = defaultdict(float)
        for t, w, _ in obs:
            by_len[len(t)] += w
        length = max(by_len, key=by_len.get)
        group = [o for o in obs if len(o[0]) == length]
        has_probs = any(p is not None for _, _, p in group)

        chars, confs = [], []
        for i in range(length):
            votes: dict[str, float] = defaultdict(float)
            for t, w, _ in group:
                votes[t[i]] += w
            ch = max(votes, key=votes.get)
            chars.append(ch)
            if has_probs:
                confs.append(max(
                    (p[i] for t, _, p in group if p is not None and t[i] == ch),
                    default=0.0,        # không lần nào có xác suất cho ký tự này => cảnh báo
                ))
        return "".join(chars), confs

    def best(self, track_id: int) -> str | None:
        return self.best_conf(track_id)[0]

    def summary(self) -> dict[int, tuple[str | None, int]]:
        return {tid: (self.best(tid), self.votes(tid)) for tid in self._obs}