"""`kit load-probe`: đo sức chịu tải của service để đặt số worker của Scanner và giới hạn tốc độ của proxy
(docs/features/F02-load-probe.md). Không dùng để đặt số tester: tester gửi rất ít request.

Chỉ gửi GET tới các collection trong surface-map.json (không ghi, không system operation). Bỏ trước các path tự nó
trả 5xx. Đo p50, p95, lỗi và request/giây ở 1, 2, 4, 8, 16 luồng.
Luật điểm bão hòa (`recommend`): một mức "tốt" khi không lỗi và p95 <= --p95-cap-ms. Dừng tăng tải ngay khi một mức
không tốt, để không đẩy service (có thể dùng chung) vào quá tải. Trong các mức tốt, lấy số luồng nhỏ nhất đạt ít nhất
90% thông lượng lớn nhất; nếu mức ngay trên số đó đã không tốt thì lùi một mức (chưa biết điểm sập nằm ở đâu giữa hai
mức). Đó là số worker đề xuất cho Scanner; 80% thông lượng ở mức đó là giới hạn tốc độ đề xuất cho proxy.
Con số phụ thuộc phần cứng, DB và cách dựng service: chỉ dùng cho đúng môi trường vừa đo.
Kết quả ở /work/out/load-probe.json; `kit st-scan` đọc số worker từ đây khi không truyền --workers.
"""
import json
import threading
import time

from kitcore import OUT, account_headers, accounts, base_url, session, write_json

LEVELS = (1, 2, 4, 8, 16)
SATURATION = 0.9
RATE_SHARE = 0.8


def _targets(limit):
    f = OUT / "surface-map.json"
    if not f.exists():
        raise SystemExit("chưa có surface-map.json, chạy `kit surface` trước")
    smap = json.loads(f.read_text())
    paths = [c["path"] for c in smap.get("collections", []) if "{" not in c["path"]]
    return paths[:limit]


def _measure(base, headers, paths, n, per_level):
    work = (paths * (per_level // max(1, len(paths)) + 1))[:per_level]
    lat, err, lock = [], [0], threading.Lock()

    def worker(items):
        s = session("load-probe", headers)
        for p in items:
            t0 = time.time()
            try:
                ok = s.get(base + p, timeout=30).status_code < 500
            except Exception:  # noqa: BLE001
                ok = False
            with lock:
                lat.append((time.time() - t0) * 1000)
                err[0] += 0 if ok else 1

    th = [threading.Thread(target=worker, args=(work[i::n],)) for i in range(n)]
    t0 = time.time()
    for t in th:
        t.start()
    for t in th:
        t.join()
    wall = time.time() - t0
    lat.sort()
    q = lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))], 1) if lat else None  # noqa: E731
    return {"threads": n, "requests": len(lat), "errors": err[0], "p50_ms": q(0.5), "p95_ms": q(0.95),
            "rps": round(len(lat) / wall, 1) if wall else None}


def _good(r, cap):
    return not r["errors"] and r["p95_ms"] is not None and r["p95_ms"] <= cap and r["rps"]


def recommend(rows, cap):
    """(số worker, giới hạn req/s) từ các mức đã đo theo thứ tự tăng dần; mức cuối có thể là mức hỏng."""
    good = [r for r in rows if _good(r, cap)]
    if not good:
        return 1, None
    top = max(r["rps"] for r in good)
    pick = min((r for r in good if r["rps"] >= SATURATION * top), key=lambda r: r["threads"])
    i = rows.index(pick)
    if i + 1 < len(rows) and not _good(rows[i + 1], cap) and i > 0:
        pick = rows[i - 1]
    return pick["threads"], round(RATE_SHARE * pick["rps"], 1)


def run(a):
    acc = a.account or (accounts()[0]["name"] if accounts() else None)
    headers = account_headers(acc)
    paths = _targets(a.limit)
    if not paths:
        raise SystemExit("surface-map.json không có collection nào để đo")
    base = base_url().rstrip("/")
    # Khởi động: bỏ path tự nó trả 5xx hoặc lỗi kết nối khi chỉ có một request (lỗi của service, không phải do tải),
    # để "lỗi" ở các mức sau chỉ còn lỗi do tải.
    s = session("load-probe", headers)
    bad = []
    for p in paths:
        try:
            if s.get(base + p, timeout=30).status_code >= 500:
                bad.append(p)
        except Exception:  # noqa: BLE001
            bad.append(p)
    paths = [p for p in paths if p not in bad]
    if not paths:
        raise SystemExit("mọi collection đều lỗi khi gọi đơn lẻ: service chưa sẵn sàng")
    rows = []
    for n in LEVELS:
        rows.append(_measure(base, headers, paths, n, a.requests))
        if not _good(rows[-1], a.p95_cap_ms):
            break  # dừng tăng tải: service đã chậm hoặc lỗi ở mức này
    workers, rate = recommend(rows, a.p95_cap_ms)
    write_json(OUT / "load-probe.json", {"account": acc, "n_paths": len(paths), "excluded_5xx_paths": bad, "levels": rows,
                                         "recommended_scanner_workers": workers, "recommended_rate_limit_rps": rate,
                                         "rule": f"mức tốt: không lỗi, p95 <= {a.p95_cap_ms} ms; dừng ở mức đầu tiên không tốt; "
                                                 f"số luồng nhỏ nhất đạt {int(SATURATION * 100)}% thông lượng lớn nhất, "
                                                 f"lùi một mức nếu mức ngay trên không tốt; giới hạn tốc độ = "
                                                 f"{int(RATE_SHARE * 100)}% thông lượng ở mức đó"})
    for r in rows:
        print(f"{r['threads']} luồng: p50 {r['p50_ms']} ms, p95 {r['p95_ms']} ms, lỗi {r['errors']}/{r['requests']}, "
              f"{r['rps']} req/s")
    print(f"đề xuất: {workers} worker cho Scanner, giới hạn tốc độ {rate} req/s (chi tiết /work/out/load-probe.json)")
