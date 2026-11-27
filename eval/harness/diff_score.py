"""Chấm vi sai: chạy chính test của agent trên bản lỗi và bản vá (eval-v1 Mode 1, phần Kiểm).

    diff_score.py replay <thư mục lượt> --buggy <case> --fixed <case> --out <dir> [--mode isolated|chain-legacy]
    diff_score.py check-reset <case> [--run <lượt>] [--times 3]
    diff_score.py compare-reset <thư mục lượt> --buggy <case> --fixed <case>
    diff_score.py classify <dir>
    diff_score.py attribute <dir> --patches <fix-patches/> --image <image gốc> --root <thư mục package trong image>

`replay`: mỗi bản reset dữ liệu rồi chạy lần lượt mọi test và kịch bản agent viết (kịch bản mang tên `scn-<tên>`; bỏ
suite-*, snap-* do harness sinh) theo đúng thứ tự agent chạy lần đầu, lặp `--repeat`
lần (mỗi lần reset lại). Test chạy trong container (assertion là biểu thức Python do agent viết, không chạy trên host).
`classify`: xếp loại từng test và từng kỳ vọng agent kết luận không đạt. Không cần đáp án.
`attribute`: với mỗi test khác biệt (fail ở bản lỗi, pass ở bản vá), dựng bản "gốc cộng đúng một bản vá" cho từng bản
vá; test pass ở bản nào thì quy cho lỗi đó. Tên bản vá là tên lỗi, nên `attribution.json` là dữ liệu kín như đáp án.

Mặc định `--mode isolated`: chấm có cô lập theo design-notes/14 (harness/isolate.py: chạy riêng 2 lượt bằng reset nóng,
chạy chuỗi, delta debugging, ghép hai bản, xác nhận 5xx; quy lỗi chạy tiền tố). `--mode chain-legacy`: cách cũ (chạy
chuỗi `--repeat` lần) để đối chiếu.
`check-reset`: so ảnh chụp (dữ liệu, schema DB, file, GET lấy từ OpenAPI) sau reset nóng với sau reset đầy đủ.
`compare-reset`: chạy riêng mọi mục bằng reset nóng và bằng reset đầy đủ trên cả hai bản, đếm mục khác chữ ký.

Màn hình chỉ in số đếm: phiên chỉnh agent không đọc chi tiết lỗi của repo eval.

Giới hạn: tiền đề agent dựng ngoài test hoặc kịch bản (kit build, curl, kịch bản khác) không được dựng lại; test dựa
vào tiền đề đó thường fail ở cả hai bản và không tính là bắt được lỗi. Cổng v4 từ 26/11 chặn loại test này. Kịch bản
BLOCKED (bước dựng tiền đề hỏng) xếp vào `loi_ha_tang`.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

DIFF, BOTH_FAIL, BOTH_PASS, REVERSE, FLAKY, INFRA = (
    "khac_biet", "fail_ca_hai", "pass_ca_hai", "nguoc", "khong_on_dinh", "loi_ha_tang")
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
KIT_DIR = Path(__file__).resolve().parents[4] / "src" / "agent_kit"
# Chạy từng test một tiến trình: một test hỏng (sai cú pháp, tài khoản lạ) không kéo đổ các test sau.
SCN = "scn-"  # tiền tố khóa của kịch bản trong replay.json; tên vẫn chứa id kỳ vọng nên ghép được như test
LOOP = ('for n in "$@"; do case "$n" in scn-*) c=scenario; m="${n#scn-}";; *) c=test; m="$n";; esac; '
        '/opt/tools/bin/python3 /kit/bin/kit "$c" run "$m" >/dev/null 2>&1 || true; done')


def jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def item_order(out_dir):
    """Khóa của mọi test và kịch bản theo thời điểm agent chạy lần đầu; cái chưa từng chạy xếp cuối theo tên."""
    first, have = {}, []
    for sub, prefix in (("tests", ""), ("scenarios", SCN)):
        d = Path(out_dir) / sub
        names = {p.stem for p in d.glob("*.json") if NAME_RE.match(p.stem) and not p.stem.startswith(("suite-", "snap-"))}
        have += [prefix + n for n in names]
        for i, r in enumerate(jsonl(d / "results.jsonl")):
            if r.get("name") in names:
                first.setdefault(prefix + r["name"], (str(r.get("time") or ""), i))
    return sorted(first, key=lambda k: (first[k], k)) + sorted(set(have) - set(first))


def outcome(rec):
    """PASS, FAIL hoặc ERROR (không chạy được, không nhận được response, hoặc kịch bản bị chặn ở tiền đề)."""
    if rec is None:
        return "ERROR"
    if "steps" in rec:  # kết quả kịch bản
        return rec.get("result") if rec.get("result") in ("PASS", "FAIL") else "ERROR"
    if (rec.get("response") or {}).get("status") is None:
        return "ERROR"
    return rec.get("result") or "ERROR"


def classify_test(buggy, fixed):
    """buggy, fixed: danh sách kết quả qua các lần lặp."""
    if not buggy or not fixed or "ERROR" in buggy + fixed:
        return INFRA
    if len(set(buggy)) > 1 or len(set(fixed)) > 1:
        return FLAKY
    return {("FAIL", "PASS"): DIFF, ("FAIL", "FAIL"): BOTH_FAIL,
            ("PASS", "PASS"): BOTH_PASS, ("PASS", "FAIL"): REVERSE}[(buggy[0], fixed[0])]


def tests_of(rid, names):
    return [n for n in names if re.search(rf"(^|[-_]){re.escape(rid)}([-_]|$)", n)]


def final_outcomes(out_dir):
    """id kỳ vọng -> kết luận cuối của agent (dòng ghi sau cùng thắng)."""
    return {r.get("id"): r.get("outcome") for r in jsonl(Path(out_dir) / "requirements-results.jsonl")}


def judge_requirements(classes, verdicts):
    """Mỗi kỳ vọng agent kết luận fail được xếp theo bằng chứng chạy lại."""
    rows = {}
    for rid, v in verdicts.items():
        if v != "fail":
            continue
        mine = tests_of(rid, classes)
        got = {classes[n] for n in mine}
        if DIFF in got:
            kind = "co_bang_chung"
        elif BOTH_FAIL in got:
            kind = "nghi_bao_nham"  # có thể là lỗi vốn có chưa vá: phiên mù xem riêng
        elif got and got <= {BOTH_PASS}:
            kind = "khong_bang_chung"
        else:
            kind = "khong_xac_dinh"
        rows[rid] = {"kind": kind, "tests": mine}
    return rows


def summarize(replay, verdicts):
    if replay.get("mode", "chain-legacy") == "isolated":  # lớp đã xếp lúc chạy (isolate.merge), gồm khong_xac_dinh
        classes = {n: replay["rows"][n]["class"] for n in replay["tests"]}
    else:
        classes = {n: classify_test(r.get("buggy") or [], r.get("fixed") or []) for n, r in replay["tests"].items()}
    reqs = judge_requirements(classes, verdicts)
    linked = {n for rid in verdicts for n in tests_of(rid, classes)}
    in_fail = {n for r in reqs.values() for n in r["tests"]}
    return {"tests": classes, "requirements": reqs, "counts": {
        "tests": dict(Counter(classes.values())), "n_tests": len(classes),
        "tests_khong_gan_ky_vong": len(set(classes) - linked),
        "ky_vong_fail": dict(Counter(r["kind"] for r in reqs.values())), "n_ky_vong_fail": len(reqs),
        # test lộ khác biệt nhưng agent không kết luận không đạt: không tính điểm, chỉ để biết
        "test_khac_biet_ngoai_ket_luan": sum(1 for n, c in classes.items() if c == DIFF and n not in in_fail)},
        **({"isolation": {**replay.get("isolation", {}), "cat_theo_ket_qua_goc": replay.get("original_cut", "N/A"),
                          "mode": "isolated"}} if replay.get("mode") == "isolated" else {})}


def attribute_tests(names, passes_with):
    """names: test cần quy; passes_with: {bản vá: tập test pass khi chỉ áp bản vá đó}."""
    out = {}
    for n in names:
        hit = sorted(p for p, ok in passes_with.items() if n in ok)
        out[n] = {"patches": hit, "kind": "mot_loi" if len(hit) == 1 else "khong_quy_duoc" if not hit else "nhieu_loi"}
    return out


# ---------------------------------------------------------------- phần cần Docker

def _bench():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bench
    return bench


def run_pass(bench, c, run_dir, names, keep=None):
    """Chạy các test một lượt trên service đang bật của case (đã reset). Trả {tên: PASS|FAIL|ERROR}."""
    run_dir = Path(run_dir)
    with tempfile.TemporaryDirectory(prefix="diffscore-") as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(run_dir / "workspace" / "input", work / "input")
        shutil.copytree(run_dir / "workspace" / "out", work / "out", ignore=shutil.ignore_patterns(".*"))
        logs = {prefix: work / "out" / sub / "results.jsonl" for sub, prefix in (("tests", ""), ("scenarios", SCN))}
        for res in logs.values():
            res.unlink(missing_ok=True)
        url = f"http://{bench.TARGET_HOST}:8000{c.get('base_path', '')}"
        subprocess.run(["docker", "run", "--rm", "--network", c["edge_net"], "-v", f"{work}:/work",
                        "-v", f"{KIT_DIR}:/kit:ro", "-e", f"API_URL={url}", "-e", f"SPEC_NAME={c['spec']}",
                        bench.AGENT_IMAGE, "bash", "-c", LOOP, "diffscore", *names],
                       check=True, timeout=120 + 90 * len(names))
        last = {prefix + str(r.get("name")): r for prefix, res in logs.items() for r in jsonl(res)}
        if keep:
            Path(keep).parent.mkdir(parents=True, exist_ok=True)
            Path(keep).write_text("".join(res.read_text() for res in logs.values() if res.exists()))
    return {n: outcome(last.get(n)) for n in names}


def prepare(bench, c):
    bench.ensure_target_alias(c)
    bench.proxy_admin_logfile(c, "")  # request chấm lại không ghi vào traffic của lượt nào
    bench.cmd_reset(c)


def originals_of(out_dir, names):
    """Kết quả gốc lúc agent chạy (bản ghi sau cùng của mỗi mục) hoặc None nếu lượt không ghi kết quả."""
    got = {}
    for sub, prefix in (("tests", ""), ("scenarios", SCN)):
        for r in jsonl(Path(out_dir) / sub / "results.jsonl"):
            if prefix + str(r.get("name")) in names:
                got[prefix + str(r["name"])] = r
    return got or None


def cmd_replay(a):
    if a.mode == "chain-legacy":
        return cmd_replay_legacy(a)
    import isolate
    bench = _bench()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    run_dir = Path(a.run).resolve()
    names = item_order(run_dir / "workspace" / "out")
    if not names:
        raise SystemExit("lượt không có test nào")
    cb, cf = bench.load_case(a.buggy), bench.load_case(a.fixed)
    with isolate.DockerBackend(bench, cb, run_dir, KIT_DIR) as bb, isolate.DockerBackend(bench, cf, run_dir, KIT_DIR) as bf:
        rows, iso = isolate.score_run(bb, bf, names)
        orig = originals_of(run_dir / "workspace" / "out", set(names))
        oc = "N/A"
        if orig is not None:
            eb, ef = isolate.Engine(bb, build="buggy"), isolate.Engine(bf, build="fixed")
            oc = isolate.original_cut(eb, ef, names, orig, rows, bench.load_traffic(run_dir / "traffic.jsonl"))
            iso["reset_nong"] += eb.n_warm + ef.n_warm
            iso["reset_day_du"] += eb.n_full + ef.n_full
        bench.cmd_reset(cb)  # trả dữ liệu về fixture cho lượt đo sau
        bench.cmd_reset(cf)
    data = {"run": str(run_dir), "buggy": a.buggy, "fixed": a.fixed, "mode": "isolated",
            "tests": {n: {"buggy": isolate.legacy_lists(rows[n], "buggy"), "fixed": isolate.legacy_lists(rows[n], "fixed")}
                      for n in names},
            "rows": rows, "isolation": iso, "original_cut": oc}
    (out / "replay.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    cmd_classify(argparse.Namespace(dir=a.out))


def cmd_replay_legacy(a):
    bench = _bench()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    run_dir = Path(a.run).resolve()
    names = item_order(run_dir / "workspace" / "out")
    if not names:
        raise SystemExit("lượt không có test nào")
    data = {"run": str(run_dir), "buggy": a.buggy, "fixed": a.fixed, "repeat": a.repeat, "mode": "chain-legacy",
            "tests": {n: {"buggy": [], "fixed": []} for n in names}}
    for build, cid in (("buggy", a.buggy), ("fixed", a.fixed)):
        c = bench.load_case(cid)
        for i in range(a.repeat):
            prepare(bench, c)
            for n, r in run_pass(bench, c, run_dir, names, out / "raw" / f"{build}-{i + 1}.jsonl").items():
                data["tests"][n][build].append(r)
            (out / "replay.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
        bench.cmd_reset(c)  # trả dữ liệu về fixture cho lượt đo sau
    cmd_classify(argparse.Namespace(dir=a.out))


def cmd_classify(a):
    d = Path(a.dir)
    replay = json.loads((d / "replay.json").read_text())
    res = summarize(replay, final_outcomes(Path(replay["run"]) / "workspace" / "out"))
    (d / "classes.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res["counts"], ensure_ascii=False, indent=1))


def build_variants(patches, image, root, base):
    """Với mỗi bản vá: chép file gốc từ image, áp đúng bản vá đó. Trả {tên: [(file trên host, đường dẫn trong image)]}."""
    base = Path(base)
    files = {p.name: sorted(set(re.findall(r"^\+\+\+ b/(\S+)", p.read_text(), re.M))) for p in patches}
    orig = base / "orig"
    cid = subprocess.run(["docker", "create", image], capture_output=True, text=True, check=True).stdout.strip()
    try:
        for rel in sorted({f for v in files.values() for f in v}):
            (orig / rel).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["docker", "cp", f"{cid}:{root}/{rel}", str(orig / rel)], capture_output=True)
    finally:
        subprocess.run(["docker", "rm", cid], capture_output=True)
    out = {}
    for p in patches:
        tree = base / p.name
        for rel in files[p.name]:
            if (orig / rel).exists():
                (tree / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(orig / rel, tree / rel)
        tree.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["git", "apply", "-p1", str(p.resolve())], cwd=tree, capture_output=True, text=True,
                           env={**os.environ, "GIT_CEILING_DIRECTORIES": str(base)})
        missing = [rel for rel in files[p.name] if not (tree / rel).exists()]
        if r.returncode != 0 or missing:
            raise SystemExit(f"bản vá thứ {patches.index(p) + 1} không áp riêng được trên bản gốc")
        out[p.name] = [(tree / rel, f"{root}/{rel}") for rel in files[p.name]]
    return out


def cmd_attribute(a):
    """Dựng lần lượt từng bản một-vá trên project của case bản lỗi, chạy các test khác biệt, rồi trả lại bản lỗi."""
    import yaml
    bench = _bench()
    d = Path(a.dir).resolve()
    replay = json.loads((d / "replay.json").read_text())
    classes = json.loads((d / "classes.json").read_text())["tests"]
    names = [n for n in replay["tests"] if classes.get(n) == DIFF]
    if not names:
        print("không có test khác biệt để quy")
        return
    # Chỉ chạy các test khác biệt, theo thứ tự cũ: test phải tự chứa (cổng v4), nên không cần chạy cả bộ.
    every = names
    c = bench.load_case(a.case or replay["buggy"])
    compose_file = c["dir"] / c["env"]["compose"]
    patches = sorted(Path(a.patches).glob("*.diff"))
    if a.only:  # giới hạn các bản vá cần thử (lỗi thuộc phạm vi ticket) cho kịp thời gian
        want = {x.strip() for x in Path(a.only).read_text().splitlines() if x.strip()}
        patches = [p for p in patches if p.name in want]
    passes = {}
    work = d / "variants"
    shutil.rmtree(work, ignore_errors=True)
    variants = build_variants(patches, a.image, a.root, work)
    # compose phân giải đường dẫn tương đối theo thư mục của file, nên bản tạm nằm cạnh file gốc
    override = compose_file.with_name(f".diffscore-{os.getpid()}.yml")
    original = c["env"]["compose"]
    old_env = os.environ.get("BENCH_COMPOSE")
    try:
        for i, (name, mounts) in enumerate(variants.items(), 1):
            doc = yaml.safe_load(compose_file.read_text())
            doc["services"][a.service].setdefault("volumes", []).extend(f"{h}:{t}:ro" for h, t in mounts)
            override.write_text(yaml.safe_dump(doc, sort_keys=False))
            c["env"]["compose"] = str(override)
            os.environ["BENCH_COMPOSE"] = str(override)
            bench.compose(c, "up", "-d", a.service)
            if replay.get("mode") == "isolated":
                import isolate
                prefixes = {n: isolate.row_prefix(replay["rows"][n]) for n in names}
                with isolate.DockerBackend(bench, c, replay["run"], KIT_DIR) as be:
                    passes[name] = isolate.attribute_items(isolate.Engine(be), names, prefixes)
            else:
                prepare(bench, c)
                res = run_pass(bench, c, replay["run"], every)
                passes[name] = {n for n in names if res[n] == "PASS"}
            print(f"bản vá {i}/{len(variants)}: {len(passes[name])} test chuyển sang pass", flush=True)
    finally:
        c["env"]["compose"] = original
        if old_env is None:
            os.environ.pop("BENCH_COMPOSE", None)
        else:
            os.environ["BENCH_COMPOSE"] = old_env
        override.unlink(missing_ok=True)
        bench.compose(c, "up", "-d", a.service)
        bench.cmd_reset(c)
    res = attribute_tests(names, passes)
    (d / "attribution.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    reqs = json.loads((d / "classes.json").read_text())["requirements"]
    caught = {p for r in reqs.values() for n in r["tests"] for p in (res.get(n) or {}).get("patches", [])
              if res[n]["kind"] == "mot_loi"}
    print(json.dumps({"test_khac_biet": len(names), "quy_duoc": dict(Counter(v["kind"] for v in res.values())),
                      "loi_bat_duoc_khac_nhau": len(caught)}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("replay")
    r.add_argument("run")
    r.add_argument("--buggy", required=True)
    r.add_argument("--fixed", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--repeat", type=int, default=2, help="chỉ cho --mode chain-legacy")
    r.add_argument("--mode", choices=("isolated", "chain-legacy"), default="isolated")
    cr = sub.add_parser("check-reset")
    cr.add_argument("case")
    cr.add_argument("--run", help="lượt có traffic.jsonl: phát lại request ghi của nó để làm bẩn (thêm vào phần tự sinh)")
    cr.add_argument("--times", type=int, default=3)
    cr.add_argument("--gets", type=int, default=14)
    cp = sub.add_parser("compare-reset")
    cp.add_argument("run")
    cp.add_argument("--buggy", required=True)
    cp.add_argument("--fixed", required=True)
    k = sub.add_parser("classify")
    k.add_argument("dir")
    t = sub.add_parser("attribute")
    t.add_argument("dir")
    t.add_argument("--patches", required=True)
    t.add_argument("--image", required=True)
    t.add_argument("--root", required=True)
    t.add_argument("--service", default="sut")
    t.add_argument("--only", help="file liệt kê tên bản vá cần thử (mỗi dòng một tên)")
    t.add_argument("--case", help="case bản lỗi để dựng biến thể (mặc định case trong replay.json), dùng khi chạy song song")
    a = ap.parse_args()
    import reset_check
    {"replay": cmd_replay, "classify": cmd_classify, "attribute": cmd_attribute,
     "check-reset": lambda x: reset_check.cmd_check_reset(_bench(), x),
     "compare-reset": lambda x: reset_check.cmd_compare_reset(_bench(), x, item_order, KIT_DIR)}[a.cmd](a)


if __name__ == "__main__":
    main()
