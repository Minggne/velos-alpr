from alpr.postprocess import fix_vn_plate
from alpr.tracking import TrackAggregator


def test_fix_cases():
    cases = {
        "29A-123.45": "29A12345",     # chuẩn hóa dấu
        "S1F12345": "51F12345",       # tỉnh: S -> 5
        "5IF12345": "51F12345",       # tỉnh: I -> 1
        "51F1234S": "51F12345",       # số đăng ký: S -> 5
        "51812345": "51B12345",       # series: 8 -> B
        "59XI12345": "59X112345",     # xe máy: I -> 1 ở series
        "59X112345": "59X112345",     # xe máy đúng, giữ nguyên
        "29MD112345": "29MD112345",   # kiểu MĐ1, giữ nguyên
    }
    for src, expected in cases.items():
        r = fix_vn_plate(src)
        assert r.text == expected, (src, r.text, expected)
        assert r.valid, src


def test_unfixable_and_province():
    assert not fix_vn_plate("29A123").valid          # quá ngắn
    assert not fix_vn_plate("O9A12345").province_ok  # mã tỉnh 09


def test_aggregator():
    agg = TrackAggregator()
    for t, s in [("51F12345", 0.9), ("51F12845", 0.5), ("51F12345", 0.8)]:
        agg.add(1, t, s)
    assert agg.best(1) == "51F12345"

    agg.add(2, "51F12345", 0.5, True)
    agg.add(2, "51F12346", 0.9, False)               # sai định dạng -> trọng số thấp
    assert agg.best(2) == "51F12345"

    agg.add(3, "51F12345", 0.9)
    agg.add(3, "51F123456", 0.2)                     # nhóm độ dài ít phiếu bị bỏ
    assert agg.best(3) == "51F12345"

def test_char_conf():
    # lần 1 không chắc (0.4), lần 2 chắc chắn (0.99) -> hết cảnh báo
    agg = TrackAggregator()
    p1, p2 = [0.99] * 8, [0.99] * 8
    p1[3] = 0.4
    agg.add(1, "51F82345", 0.9, True, p1)
    agg.add(1, "51F82345", 0.9, True, p2)
    text, confs = agg.best_conf(1)
    assert text == "51F82345" and confs[3] >= 0.9 and confs[0] >= 0.9

    # mọi lần đọc đều thấp -> vẫn cảnh báo
    agg.add(2, "51F82345", 0.9, True, [0.99, 0.99, 0.99, 0.5, 0.99, 0.99, 0.99, 0.99])
    agg.add(2, "51F82345", 0.9, True, [0.99, 0.99, 0.99, 0.6, 0.99, 0.99, 0.99, 0.99])
    assert agg.best_conf(2)[1][3] < 0.9

    # đọc thay đổi giữa các lần (8 rồi 3), cả hai đều thấp -> cảnh báo
    pa, pb = [0.99] * 8, [0.99] * 8
    pa[3], pb[3] = 0.6, 0.6
    agg.add(3, "51F82345", 0.9, True, pa)
    agg.add(3, "51F32345", 0.9, True, pb)
    assert agg.best_conf(3)[1][3] < 0.9

if __name__ == "__main__":
    test_fix_cases()
    test_unfixable_and_province()
    test_aggregator()
    test_char_conf()
    print("Tất cả test đều qua.")