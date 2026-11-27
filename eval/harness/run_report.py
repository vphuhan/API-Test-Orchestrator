"""Điền mẫu report mỗi lượt (wiki, Mode 1, eval-v1) từ dữ liệu của lượt chạy và kết quả chấm vi sai.

    python3 harness/run_report.py --name 2026-11-26-v4 --run results/<run-id> [--run ...] [--diff results/diffscore/<x> ...]
        [--core <file kín: mỗi dòng một tên bản vá của nhóm chính>] [--purpose "..."] [--baseline <run-id>]
        [--out <file.md>] [--force]

Mỗi `--run` là thư mục `results/<run-id>` (hoặc sâu hơn tới thư mục case). Mỗi `--diff` là thư mục `diff_score.py` đã ghi
`replay.json`, `classes.json` và (nếu đã chạy `attribute`) `attribution.json`; script tự ghép theo đường dẫn lượt.

Chỉ điền số tính được từ file. Ô cần phiên chấm hoặc người nhận xét giữ nguyên dấu `…`. Report chỉ chứa số đếm: không
ghi tên lỗi, tên test hay nội dung requirement. Mặc định ghi vào `wiki/docs/thi-nghiem/v4/luot/` và thêm trang vào
`wiki/site.yml`.
"""
import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

WIKI = Path(__file__).resolve().parents[2] / "wiki"
TEMPLATE = WIKI / "docs" / "thi-nghiem" / "v4" / "mau-bao-cao.md"
SITE_ANCHOR = "file: thi-nghiem/v4/mau-bao-cao.md}\n"
NA = "N/A"


def load_json(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def events(path):
    for line in Path(path).read_text(errors="replace").splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict):
            yield o


def agent_stats(run_dir, variant):
    """Model theo message, token và dấu hiệu đổi model của các stage agent. Stage khai `model` riêng (đọc log) bỏ qua."""
    stages = [s["name"] for s in variant.get("stages", []) if s.get("type") == "codex" and not s.get("model")]
    wanted = variant.get("claude_model")
    models, tokens, seen, fallback, found = Counter(), Counter(), set(), False, False
    for name in stages:
        f = run_dir / "workspace" / "out" / f"agent-events-{name}.jsonl"
        if not f.exists():
            continue
        for o in events(f):
            if o.get("type") == "system" and o.get("subtype") == "model_refusal_fallback":
                fallback = True
            elif o.get("type") == "assistant":
                m = (o.get("message") or {}).get("model")
                if m and m != "<synthetic>":
                    models[m] += 1
            elif o.get("type") == "result" and o.get("modelUsage"):
                key = json.dumps(o["modelUsage"], sort_keys=True)
                if key in seen:  # cùng một kết quả bị in hai lần
                    continue
                seen.add(key)
                found = True
                for u in o["modelUsage"].values():
                    tokens["in"] += sum(u.get(k, 0) for k in
                                        ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
                    tokens["out"] += u.get("outputTokens", 0)
    other = bool(wanted) and any(m != wanted for m in models)
    return {"models": models, "tokens": tokens if found else None, "swapped": fallback or other, "checked": bool(models)}


def find_runs(paths):
    metas = []
    for p in paths:
        p = Path(p).resolve()
        hits = sorted(p.rglob("meta.json")) if p.is_dir() else []
        if not hits:
            raise SystemExit(f"không thấy meta.json dưới {p}")
        metas += hits
    runs = []
    for m in metas:
        d, meta = m.parent, load_json(m, {})
        v = meta.get("variant") or {}
        gate = d / "workspace" / "out" / "gate-qc.log"
        done = bool(re.search(r"exit 0\s*$", gate.read_text(errors="replace"))) if gate.exists() else None
        runs.append({"dir": d, "id": d.parent.parent.name, "meta": meta, "variant": v, "ticket": meta.get("ticket"),
                     "done": done, **agent_stats(d, v)})
    return runs


def load_diffs(paths, runs, core):
    by_run = {}
    for p in paths:
        p = Path(p).resolve()
        rep, cls = load_json(p / "replay.json"), load_json(p / "classes.json")
        if not rep or not cls:
            raise SystemExit(f"{p} thiếu replay.json hoặc classes.json")
        run = Path(rep["run"]).resolve()
        if run not in {r["dir"] for r in runs}:
            raise SystemExit(f"{p} chấm một lượt không nằm trong --run")
        att = load_json(p / "attribution.json")
        if att is None and not cls["counts"]["tests"].get("khac_biet"):
            att = {}  # không có test khác biệt thì attribute không ghi file
        caught = None
        if att is not None:
            caught = {x for q in cls["requirements"].values() for n in q["tests"]
                      if (att.get(n) or {}).get("kind") == "mot_loi" for x in att[n]["patches"]}
        mode = rep.get("mode") or "chain-legacy"  # replay.json cũ không ghi mode
        isolation = (cls.get("isolation") or rep.get("isolation")) if mode == "isolated" else None
        by_run[run] = {"dir": p, "replay": rep, "counts": cls["counts"], "att": att, "caught": caught,
                       "mode": mode, "isolation": isolation,
                       "original_cut": rep.get("original_cut", "N/A") if mode == "isolated" else None,
                       "core": None if caught is None or core is None else caught & core}
    return by_run


class Page:
    """Điền bảng của mẫu theo (mục, ô đầu dòng). Mẫu đổi mà không khớp thì báo lỗi, không lặng lẽ bỏ qua."""

    def __init__(self, text):
        self.lines = text.split("\n")

    def row(self, section, key, *values):
        sec = ""
        for i, line in enumerate(self.lines):
            if line.startswith("## "):
                sec = line[3:]
            if not sec.startswith(section) or not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells[0].replace("*", "") != key:
                continue
            for j, v in enumerate(values, 1):
                if v is not None:
                    cells[j] = str(v)
            self.lines[i] = "| " + " | ".join(cells) + " |"
            return
        raise SystemExit(f"mẫu report không có dòng '{key}' ở mục '{section}'")

    def text(self):
        return "\n".join(self.lines)


def isolation_rows(p, diffs):
    """Mục 5, bảng cô lập: cộng số của các lượt chấm cách `isolated`. Lượt chấm cách cũ không có các số này."""
    isos = [d["isolation"] or {} for d in diffs.values() if d["mode"] == "isolated"]
    if not isos:
        return
    old = len(diffs) - len(isos)
    note = f" (thêm {old} lượt chấm cách cũ, không có số này)" if old else ""

    def tot(*keys):
        # khóa đầu là tên hiện hành; khóa sau là tên cũ (replay.json trước sửa lần 1 của design-notes/14)
        return sum(next((i[k] for k in keys if k in i), 0) for i in isos)
    pre_rule = sum(1 for i in isos if "duoc_tien_de_dat_cuu" not in i)
    pre_note = f" ({pre_rule} lượt chấm trước luật tiền đề đạt)" if pre_rule else ""
    p.row("5.", "Kết quả một bản chập chờn (`chap_chon`)", f"{tot('chap_chon')}{note}")
    p.row("5.", "Chỉ đạt nhờ dữ liệu có sẵn (`chi_dat_nho_du_lieu`)",
          f"{tot('chi_dat_nho_du_lieu', 'bi_trang_thai_che')}{note}")
    p.row("5.", "Delta debugging: cắt theo FAIL / theo tiền đề đạt",
          f"{tot('delta_debugging_cat_fail', 'delta_debugging')} / {tot('delta_debugging_tien_de_dat')}{pre_note}{note}")
    p.row("5.", "Được tiền đề đạt cứu", f"{tot('duoc_tien_de_dat_cuu')}{pre_note}{note}")
    p.row("5.", "Chạm trần", f"{tot('cham_tran')} mục; {tot('dd_reset_dung')} reset delta debugging{note}")
    p.row("5.", "Reset nóng (hỏng) / reset đầy đủ",
          f"{tot('reset_nong')} ({tot('reset_nong_hong')}) / {tot('reset_day_du')}{note}")
    p.row("5.", "Thời gian chấm", f"{tot('giay'):.0f} giây{note}")
    ocs = [d["original_cut"] for d in diffs.values() if d["mode"] == "isolated"]
    got = [o for o in ocs if isinstance(o, dict)]
    if got:
        s = lambda k: sum(o.get(k, 0) for o in got)
        na = f" ({len(ocs) - len(got)} lượt N/A: không ghi kết quả gốc)" if len(got) < len(ocs) else ""
        p.row("5.", "Cắt theo kết quả gốc (không tính điểm): mục / tái hiện / đạt bản vá",
              f"{s('muc')} / {s('tai_hien')} / {s('dat_ban_va')}{na}")
    else:
        p.row("5.", "Cắt theo kết quả gốc (không tính điểm): mục / tái hiện / đạt bản vá", "N/A (không ghi kết quả gốc)")


def uniq(values):
    out = []
    for v in values:
        if v is not None and str(v) not in out:
            out.append(str(v))
    return ", ".join(out) or NA


def fill(template, runs, diffs, core, name, purpose=None, baseline=None):
    t = re.sub(r'!!! note "Cách dùng"\n(?:(?: {4}.*)?\n)+', "", template)
    t = re.sub(r"^# .*$", f"# Lượt {name} (Mode 1, eval-v1)", t, count=1, flags=re.M)
    t = t.replace("# Lượt " + name + " (Mode 1, eval-v1)\n",
                  f"# Lượt {name} (Mode 1, eval-v1)\n\nSố điền tự động bằng `harness/run_report.py`; ô `…` chờ phiên chấm "
                  "hoặc nhận xét. Chỉ ghi số đếm, không ghi tên hay nội dung lỗi của tập eval.\n\n", 1)
    p = Page(t)
    tickets = [r["ticket"] for r in runs if r["ticket"]]
    per = Counter(tickets)
    models = sum((r["models"] for r in runs), Counter())
    p.row("1.", "Ngày, run-id",
          f"{uniq(dt.date.fromtimestamp(r['meta']['started']).isoformat() for r in runs)}; {uniq(r['id'] for r in runs)}")
    p.row("1.", "Mục đích (so hằng ngày, chốt version, mốc, kiểm thước)", purpose)
    p.row("1.", "Version agent, commit", uniq((r["meta"].get("fingerprint") or {}).get("git") for r in runs)
          + "; kit " + uniq((r["meta"].get("fingerprint") or {}).get("kit") for r in runs))
    p.row("1.", "Variant", uniq(r["variant"].get("name") for r in runs))
    p.row("1.", "Case lỗi, case vá",
          f"{uniq(r['meta'].get('case') for r in runs)}; {uniq(d['replay']['fixed'] for d in diffs.values())}")
    p.row("1.", "Ticket đã chạy (số lượng)", f"{len(per)}/16")
    p.row("1.", "Số lượt mỗi ticket", uniq(sorted(set(per.values()))))
    p.row("1.", "Model yêu cầu, effort", f"{uniq(r['variant'].get('claude_model') for r in runs)}, "
          f"{uniq(r['variant'].get('claude_effort') for r in runs)}")
    p.row("1.", "Model thực tế (đếm theo message)", ", ".join(f"{m}: {n}" for m, n in models.most_common()) or NA)
    p.row("1.", "Ngân sách mỗi ticket", f"{uniq(r['variant'].get('wall_minutes') for r in runs)} phút")
    p.row("1.", "Mốc so sánh (run-id)", baseline)

    swapped = [r for r in runs if r["swapped"]]
    unchecked = [r for r in runs if not r["checked"]]
    p.row("2.", "Không bị đổi model giữa chừng (agent)",
          "**Không**" if swapped else "Chưa kiểm được" if unchecked else "Đạt",
          f"{len(swapped)}/{len(runs)} lượt bị đổi model" if swapped else
          f"{len(unchecked)}/{len(runs)} lượt không có log model" if unchecked else f"{len(runs)} lượt")
    undone = [r for r in runs if r["done"] is not True]
    p.row("2.", "Mọi ticket chạy xong, không lỗi hạ tầng", "**Không**" if undone else "Cổng đạt",
          f"{len(undone)}/{len(runs)} lượt không có cổng đạt" if undone else "lỗi hạ tầng khi phát lại xem mục 5")

    counts = [d["counts"] for d in diffs.values()]
    missing = len(runs) - len(diffs)
    partial = f" (thiếu chấm vi sai {missing} lượt)" if missing else ""

    def total(group, key):
        return sum(c[group].get(key, 0) for c in counts) if counts else None

    caught_all = [d["caught"] for d in diffs.values()]
    attributed = bool(diffs) and all(c is not None for c in caught_all)
    caught = set().union(*caught_all) if attributed else None
    core_hit = caught & core if attributed and core is not None else None
    if core_hit is not None:
        p.row("3.", "Lỗi nhóm chính bắt được", f"{len(core_hit)}/{len(core)}{partial}")
        p.row("6.", "Lỗi nhóm thách thức bắt được", f"{len(caught - core)}/…{partial}")
    if counts:
        sure, doubt = total("ky_vong_fail", "khong_bang_chung"), total("ky_vong_fail", "nghi_bao_nham")
        p.row("3.", "Báo nhầm", (f"{sure} (thêm {doubt} nghi, chờ phiên mù)" if doubt else str(sure)) + partial)
        modes = Counter(d["mode"] for d in diffs.values())
        p.row("5.", "Cách chấm", "; ".join(f"`{m}` {n} lượt" for m, n in sorted(modes.items())) + partial)
        for key, label in [("khac_biet", "Khác biệt"), ("fail_ca_hai", "Fail cả hai"), ("pass_ca_hai", "Pass cả hai"),
                           ("nguoc", "Ngược"), ("khong_on_dinh", "Không ổn định"), ("loi_ha_tang", "Lỗi hạ tầng"),
                           ("khong_xac_dinh", "Mục không xác định")]:
            p.row("5.", f"{label} (`{key}`)", total("tests", key))
        p.row("5.", "Tổng số test", f"{sum(c['n_tests'] for c in counts)}{partial}")
        p.row("5.", "Không gắn requirement nào", sum(c["tests_khong_gan_ky_vong"] for c in counts))
        p.row("5.", "Có bằng chứng (`co_bang_chung`)", total("ky_vong_fail", "co_bang_chung"))
        p.row("5.", "Nghi báo nhầm (`nghi_bao_nham`), phiên mù xác nhận sai", f"{doubt} / …")
        p.row("5.", "Không bằng chứng (`khong_bang_chung`)", sure)
        p.row("5.", "Không xác định (`khong_xac_dinh`)", total("ky_vong_fail", "khong_xac_dinh"))
        p.row("5.", "Test khác biệt ngoài kết luận không đạt", sum(c["test_khac_biet_ngoai_ket_luan"] for c in counts))
        isolation_rows(p, diffs)
    if attributed:
        kinds = Counter(v["kind"] for d in diffs.values() for v in d["att"].values())
        p.row("5.", "Về đúng một lỗi", kinds["mot_loi"])
        p.row("5.", "Nhiều lỗi", kinds["nhieu_loi"])
        p.row("5.", "Không quy được", kinds["khong_quy_duoc"])

    tok = [r["tokens"] for r in runs if r["tokens"] is not None]
    if tok:
        s = sum(tok, Counter())
        note = f" (thiếu {len(runs) - len(tok)} lượt)" if len(tok) < len(runs) else ""
        p.row("6.", "Token vào, ra (agent)", f"{s['in']:,} / {s['out']:,}".replace(",", ".") + note)
    walls = [r["meta"].get("wall_s") for r in runs if r["meta"].get("wall_s")]
    if walls:
        p.row("6.", "Thời gian trung bình mỗi ticket, trần",
              f"{sum(walls) / len(walls):.0f} giây / {uniq(r['variant'].get('wall_minutes') for r in runs)} phút")

    for n in range(101, 117):
        tid = f"MEAL-{n}"
        mine = [r for r in runs if r["ticket"] == tid]
        if not mine:
            p.row("7.", tid, *["chưa chạy"] * 5)
            continue
        ds = [diffs[r["dir"]] for r in mine if r["dir"] in diffs]
        hit = fa = None
        if ds:
            if core is not None and all(d["core"] is not None for d in ds):
                hit = len(set().union(*(d["core"] for d in ds)))
            sure = sum(d["counts"]["ky_vong_fail"].get("khong_bang_chung", 0) for d in ds)
            doubt = sum(d["counts"]["ky_vong_fail"].get("nghi_bao_nham", 0) for d in ds)
            fa = f"{sure} (+{doubt} nghi)" if doubt else sure
        w = [r["meta"].get("wall_s", 0) for r in mine]
        p.row("7.", tid, None, hit, fa, None, f"{sum(w) / len(w):.0f} giây")

    p.row("9.", "Thư mục lượt chạy", ", ".join(f"`bench/results/{i}`" for i in sorted({r['id'] for r in runs})))
    if diffs:
        p.row("9.", "Kết quả chấm vi sai", ", ".join(f"`{d['dir'].name}`" for d in diffs.values()))
    return p.text()


def register(site_text, name, rel):
    """Thêm trang vào nhóm Thí nghiệm của v4, ngay sau dòng mẫu report."""
    if f"file: {rel}}}" in site_text:
        return site_text
    if SITE_ANCHOR not in site_text:
        raise SystemExit("site.yml không có dòng trang mẫu report")
    line = f'        - {{title: "Lượt {name}", role: "luot-{name}", file: {rel}}}\n'
    return site_text.replace(SITE_ANCHOR, SITE_ANCHOR + line, 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="tên trang, ví dụ 2026-11-26-v4")
    ap.add_argument("--run", action="append", required=True)
    ap.add_argument("--diff", action="append", default=[])
    ap.add_argument("--core")
    ap.add_argument("--purpose")
    ap.add_argument("--baseline")
    ap.add_argument("--out", help="ghi ra file này và không sửa site.yml")
    ap.add_argument("--force", action="store_true", help="ghi đè trang đã có (mất phần điền tay)")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", a.name):
        raise SystemExit("--name chỉ gồm chữ không dấu, số, chấm, gạch")
    core = None
    if a.core:
        core = {x.strip() for x in Path(a.core).read_text().splitlines() if x.strip() and not x.startswith("#")}
    runs = find_runs(a.run)
    diffs = load_diffs(a.diff, runs, core)
    if core is not None:
        for d in diffs.values():
            known = {x for v in (d["att"] or {}).values() for x in v["patches"]}
            if known and not known & core and not all("." in x for x in core):
                raise SystemExit("--core phải ghi đúng tên file bản vá, gồm đuôi .diff")
    text = fill(TEMPLATE.read_text(), runs, diffs, core, a.name, a.purpose, a.baseline)
    rel = f"thi-nghiem/v4/luot/{a.name}.md"
    out = Path(a.out) if a.out else WIKI / "docs" / rel
    if out.exists() and not a.force:
        raise SystemExit(f"{out} đã có; dùng --force nếu muốn ghi đè")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    if not a.out:
        site = WIKI / "site.yml"
        site.write_text(register(site.read_text(), a.name, rel))
    left = sum(line.count("…") for line in text.split("\n") if line.startswith(("|", "-", "**")))
    print(f"đã ghi {out}; còn {left} ô chờ điền tay hoặc chờ phiên chấm")
    if any(r["swapped"] for r in runs):
        print("CẢNH BÁO: có lượt bị đổi model, lượt đó không hợp lệ", file=sys.stderr)


if __name__ == "__main__":
    main()
