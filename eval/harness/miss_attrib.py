#!/usr/bin/env python3
"""Miss analysis cho lượt đã chạy (docs/features/F47-miss-analysis.md), 0 token.

    # Sinh bug card từ bug pool của F41 (lỗi upstream đã có lượt bắt)
    python3 eval/harness/miss_attrib.py cards-from-pool --case mealie-multi-eval

    # Gán khâu cho từng (lượt, lỗi); lớp riêng vào eval/private, lớp chung vào eval/results/<lượt>/<case>/
    python3 eval/harness/miss_attrib.py attrib --case mealie-multi-eval --run f35-l2 --run f35-l2-rep

    # So nhóm lượt: phân bố khâu, miss ổn định và ngẫu nhiên
    python3 eval/harness/miss_attrib.py compare --case mealie-multi-eval --group f35=f35-l2,f35-l2-rep \
        --group skill=f36-mealie-short,f36-mealie-short-rep

Card lấy từ `eval/private/<grade_as hoặc case>/catalog/*.json` (mỗi file một danh sách card). Kết quả differential replay
(`diff_replay.py`) dùng khi có ở `eval/results/diff-replay-<nhãn>/<lượt>.json`; không có thì lỗi đã chạm mà chưa báo
mang nhãn `G6-7` (chưa tách kích hoạt với nhận ra). Màn hình chỉ in lớp chung.
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import env  # noqa: E402
import miss_lib as ml  # noqa: E402


def data_root():
    """Thư mục chứa dữ liệu lượt (eval/results, eval/private): `MISS_DATA_ROOT` nếu đặt; trong worktree là checkout
    chính (results không vào git); ngoài ra là repo hiện tại."""
    if os.environ.get("MISS_DATA_ROOT"):
        return Path(os.environ["MISS_DATA_ROOT"])
    main = env.main_checkout(ROOT)
    return main if (main / "eval" / "results").exists() else ROOT


def results_root(base, case, run):
    """Lượt của case dùng chung dữ liệu có thể chạy trong worktree phụ."""
    local = ROOT / "eval" / "results"
    if not os.environ.get("MISS_DATA_ROOT") and env.grade_case(case) != case and (local / run / case).is_dir():
        return local
    return base / "eval" / "results"


def load_cards(base, case):
    cards = []
    for f in sorted((base / "eval" / "private" / env.grade_case(case) / "catalog").glob("*-cards.json")):
        try:
            data = json.loads(f.read_text())
        except ValueError:
            continue                      # file đang được ghi dở
        if isinstance(data, dict):
            data = data.get("cards") or []
        cards += [c for c in data if isinstance(c, dict) and c.get("id") and c.get("operations")]
    # card pool cùng gốc với lỗi cài sẵn (`same_as`, grader ghi): giữ card lỗi cài sẵn, không đếm hai lần
    ids = {c["id"] for c in cards}
    cards = [c for c in cards if not (c.get("same_as") and c["same_as"] in ids)]
    return cards


def run_one(base, case, run, cards, replay_label, triggered):
    results = results_root(base, case, run)
    rdir = results / run / case
    run_data = ml.load_run(rdir / "ws")
    traffic = ml.load_traffic(rdir / "traffic.jsonl")
    rp = env.evidence_dir(results, f"diff-replay-{replay_label}", case) / f"{run}.json"
    replay = json.loads(rp.read_text()) if rp.exists() else None
    if triggered is None:   # lỗi cài sẵn: tập id đã kích hoạt theo oracle, grader session ghi theo lượt
        tf = base / "eval" / "private" / case / "miss" / run / "triggered.json"
        triggered = set(json.loads(tf.read_text())) if tf.exists() else None
    rows = []
    for c in cards:
        r = ml.attribute(c, run_data, traffic, replay=replay, triggered=triggered, run_name=run, siblings=cards)
        rows.append({"card": c["id"], **r})
    return rows, replay is not None


def write_layers(base, case, run, rows, cards, replayed):
    priv = base / "eval" / "private" / case / "miss" / run
    priv.mkdir(parents=True, exist_ok=True)
    (priv / "attribution.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    s = ml.summarize(rows, cards)
    s["replay"] = replayed
    md = ml.render_md(run, s)
    text = json.dumps(s, ensure_ascii=False) + md
    leak = ml.check_leak(text, cards)
    if leak:
        raise SystemExit(f"lớp chung lộ {len(leak)} chuỗi riêng của case; không ghi")
    pub = results_root(base, case, run) / run / case
    (pub / "miss-summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    (pub / "miss-summary.md").write_text(md)
    return s, md


def cmd_cards_from_pool(a, base):
    grading = env.grade_case(a.case)
    pool = json.loads(Path(a.pool or base / "eval" / "bench" / grading / "pool.json").read_text())
    cards = ml.cards_from_pool(pool)
    out = Path(a.out or base / "eval" / "private" / grading / "catalog" / "pool-cards.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():   # gộp: giữ trường grader đã điền, cập nhật evidence, tier, repro; thêm card mới
        old = {c["id"]: c for c in json.loads(out.read_text())}
        for c in cards:
            if c["id"] in old:
                keep = old[c["id"]]
                keep.update({k: c[k] for k in ("evidence", "tier", "repro") if c.get(k) is not None})
                old[c["id"]] = keep
            else:
                old[c["id"]] = c
        cards = list(old.values())
    out.write_text(json.dumps(cards, ensure_ascii=False, indent=1))
    print(f"{len(cards)} card -> {out}")


def cmd_attrib(a, base):
    cards = load_cards(base, a.case)
    if not cards:
        raise SystemExit("chưa có card ở eval/private/<case>/catalog/")
    triggered = set(json.loads(Path(a.triggered).read_text())) if a.triggered else None
    for run in a.run:
        rows, replayed = run_one(base, a.case, run, cards, a.replay_label, triggered)
        _, md = write_layers(base, a.case, run, rows, cards, replayed)
        print(md)


def cmd_compare(a, base):
    cards = load_cards(base, a.case)
    cols = ml.ORDER[1:]
    print("| Nhóm | Lượt | Trong phạm vi | Bắt được | " + " | ".join(cols) + " |")
    print("| --- |" + " --- |" * (4 + len(cols)))
    stab = {}
    for g in a.group:
        name, _, runs = g.partition("=")
        runs = [r for r in runs.split(",") if r]
        per = []
        for run in runs:
            rows, _ = run_one(base, a.case, run, cards, a.replay_label, None)
            per.append(rows)
        tot = Counter()
        for rows in per:
            tot.update(r["stage"] for r in rows if r["stage"] != "out")
        n = len(per)
        cells = [f"{tot[s] / n:.1f}" for s in cols]
        scope = sum(v for k, v in tot.items()) / n
        print(f"| {name} | {n} | {scope:.1f} | {tot['found'] / n:.1f} | " + " | ".join(cells) + " |")
        stab[name] = ml.stability(per)
    print("\nỔn định (số card theo tỷ lệ lượt tìm thấy; miss ổn định theo khâu):")
    for name, s in stab.items():
        print(f"- {name}: tìm thấy {s['found_rate']}; miss ổn định {s['stable_miss']}; miss lẫn khâu {s['mixed_miss']}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("cards-from-pool")
    p.add_argument("--case", required=True)
    p.add_argument("--pool")
    p.add_argument("--out")
    for name in ("attrib", "compare"):
        p = sub.add_parser(name)
        p.add_argument("--case", required=True)
        p.add_argument("--replay-label", default="v3.31.0")
        if name == "attrib":
            p.add_argument("--run", action="append", required=True)
            p.add_argument("--triggered", help="JSON: id card đã kích hoạt theo oracle của case (lỗi cài sẵn)")
        else:
            p.add_argument("--group", action="append", required=True, help="tên=lượt1,lượt2")
    a = ap.parse_args()
    base = data_root()
    {"cards-from-pool": cmd_cards_from_pool, "attrib": cmd_attrib, "compare": cmd_compare}[a.cmd](a, base)


if __name__ == "__main__":
    main()
