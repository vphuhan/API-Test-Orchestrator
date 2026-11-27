"""Bộ test chạy lại được của một lượt (tầng 2, mutation score; design-notes/11-phuong-phap-do-4-tang.md).

Ba lệnh, không phụ thuộc case nào:

    testware.py export <results/<run>/<variant>/<case>> -o <gói>      # gom testware thành gói
    testware.py run <gói> --url http://127.0.0.1:PORT -o run.json       # chạy gói một lần trên service đã reset
    testware.py diff <gốc1.json> [<gốc2.json> ...] <mutant.json>        # mutant có bị diệt không

Hai loại gói:
- `kit`: lượt agent. Chỉ những gì agent để lại và chạy lại được: `out/tests/*.json` (`kit test`) và
  `out/scenarios/*.json` (`kit scenario`). Chạy bằng chính runner của kit (`kit_dir` của lượt), nên assertion và
  bước build giống hệt lúc agent chạy. Traffic thăm dò của agent không tính.
- `traffic`: lượt công cụ làm mốc (Schemathesis, EvoMaster, RESTler). Công cụ không xuất bộ test chạy lại được
  cùng định dạng, nên testware là toàn bộ request công cụ đã gửi (traffic không đánh dấu nội bộ), phát lại đúng
  thứ tự. Mỗi request là một test, kết quả là nhóm status. Cách này rộng tay với mốc (mọi request đều tính),
  tức đích của agent khó hơn chứ không dễ hơn.

Kết quả một lần chạy: danh sách mục {id, verdict, groups}; verdict là PASS/FAIL/BLOCKED (kit) hoặc None
(traffic); groups là nhóm status (2xx, 4xx, 5xx, ERR) của từng request trong mục.

Mutant bị diệt khi có mục ổn định (cùng kết quả ở mọi lần chạy bản gốc) mà trên mutant: verdict PASS thành
FAIL/BLOCKED, hoặc nhóm status của một request đổi. Mục không ổn định giữa các lần chạy bản gốc bị bỏ khỏi phép so.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
HOP = {"host", "content-length", "connection", "accept-encoding", "user-agent", "transfer-encoding"}


def group(status):
    if not isinstance(status, int):
        return "ERR"
    return f"{status // 100}xx"


# ---------------------------------------------------------------- export

def export(a):
    src = Path(a.case_dir)
    meta = json.loads((src / "meta.json").read_text()) if (src / "meta.json").exists() else {}
    variant = meta.get("variant") or {}
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    ws_out = src / "workspace" / "out"
    ws_in = src / "workspace" / "input"
    if variant.get("kind") == "tool" or a.kind == "traffic":
        n = 0
        with (out / "requests.jsonl").open("w") as fh:
            for line in (src / "traffic.jsonl").open():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("internal"):
                    continue
                body = e.get("req_body")
                if e.get("req_body_truncated"):
                    continue  # không phát lại đúng được
                hdrs = {k: v for k, v in (e.get("req_headers") or {}).items() if k.lower() not in HOP}
                fh.write(json.dumps({"id": f"r{e['id']}", "method": e["method"], "target": e["target"],
                                     "headers": hdrs, "body": body}, ensure_ascii=False) + "\n")
                n += 1
        manifest = {"kind": "traffic", "requests": n}
    else:
        kit_dir = variant.get("kit_dir", "agent_kit")
        (out / "input").mkdir()
        for f in ("accounts.json",):
            if (ws_in / f).exists():
                shutil.copy(ws_in / f, out / "input" / f)
        spec_name = None
        for p in sorted(ws_in.iterdir()) if ws_in.exists() else []:
            if p.is_file() and p.suffix in (".json", ".yaml", ".yml") and p.name != "accounts.json":
                shutil.copy(p, out / "input" / p.name)
                spec_name = spec_name or p.name
        tests = sorted(p for p in (ws_out / "tests").glob("*.json")) if (ws_out / "tests").exists() else []
        scen = sorted(p for p in (ws_out / "scenarios").glob("*.json")) if (ws_out / "scenarios").exists() else []
        for sub, files in (("tests", tests), ("scenarios", scen)):
            (out / sub).mkdir()
            for p in files:
                shutil.copy(p, out / sub / p.name)
        manifest = {"kind": "kit", "kit_dir": kit_dir, "spec": spec_name, "tests": len(tests),
                    "scenarios": len(scen)}
    manifest["source"] = str(src)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(json.dumps(manifest, ensure_ascii=False))


# ---------------------------------------------------------------- run

def run_traffic(bundle, url, extra, stop_base=None):
    import requests
    s = requests.Session()
    s.cookies.set_policy(_no_cookies())
    items = []
    for line in (bundle / "requests.jsonl").open():
        e = json.loads(line)
        body = e.get("body")
        data = None
        if isinstance(body, str) and body:
            if body.startswith("base64:"):
                import base64
                data = base64.b64decode(body[7:])
            else:
                data = body.encode()
        try:
            r = s.request(e["method"], url.rstrip("/") + e["target"], headers={**e["headers"], **extra},
                          data=data, timeout=float(os.environ.get("BENCH_REPLAY_TIMEOUT", "30")), allow_redirects=False)
            st = r.status_code
        except Exception:  # noqa: BLE001
            st = None
        it = {"id": e["id"], "verdict": None, "groups": [group(st)]}
        items.append(it)
        if stop_base is not None and it["id"] in stop_base and sig(stop_base[it["id"]]) != sig(it):
            break  # đã phân biệt được mutant: dừng sớm (chỉ dùng khi chấm mutant)
    return items


def _no_cookies():
    import http.cookiejar
    p = http.cookiejar.DefaultCookiePolicy()
    p.set_ok = lambda *a, **k: False
    p.return_ok = lambda *a, **k: False
    return p


RUNNER = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import kitcore, kittest, scenario
_orig = kitcore.session
def _sess(tool, headers=None):
    s = _orig(tool, headers)
    s.headers.update(json.loads(sys.argv[3]))
    return s
import build
for _m in (kitcore, kittest, scenario, build):
    _m.session = _sess
items = []
from pathlib import Path
b = Path(sys.argv[2])
import io, contextlib
for p in sorted((b / "tests").glob("*.json")):
    t = json.loads(p.read_text())
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            resp, checks = kittest.execute(t)
        ok = bool(checks) and all(c["ok"] for c in checks)
        items.append({"id": "test:" + p.stem, "verdict": "PASS" if ok else "FAIL", "status": resp.get("status")})
    except BaseException as e:  # noqa: BLE001
        items.append({"id": "test:" + p.stem, "verdict": "BLOCKED", "status": None, "error": str(e)[:200]})
for p in sorted((b / "scenarios").glob("*.json")):
    sc = json.loads(p.read_text())
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rec = scenario.run_one(sc)
        items.append({"id": "scenario:" + p.stem, "verdict": rec["result"],
                      "statuses": [x.get("status") for x in rec["steps"] if "method" in x]})
    except BaseException as e:  # noqa: BLE001
        items.append({"id": "scenario:" + p.stem, "verdict": "BLOCKED", "statuses": [], "error": str(e)[:200]})
print(json.dumps(items))
'''


def run_kit(bundle, url, extra, manifest):
    kd = manifest["kit_dir"]
    kit_lib = (BENCH.parents[2] / kd if kd.startswith("src/") else BENCH / kd) / "lib"
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "KIT_OUT": tmp, "KIT_INPUT": str(bundle / "input"), "API_URL": url.rstrip("/"),
               "BASE_URL": url.rstrip("/"), "KIT_BENCH": tmp, "KIT_STAGE_DEADLINE": str(Path(tmp) / "none"),
               "KIT_TRAFFIC": str(Path(tmp) / "traffic.jsonl")}
        if manifest.get("spec"):
            env["SPEC_NAME"] = manifest["spec"]
        r = subprocess.run([sys.executable, "-c", RUNNER, str(kit_lib), str(bundle), json.dumps(extra)],
                           env=env, capture_output=True, text=True, cwd=tmp)
        if r.returncode != 0:
            raise SystemExit(f"runner kit lỗi: {r.stderr[-2000:]}")
        raw = json.loads(r.stdout.strip().splitlines()[-1])
    items = []
    for x in raw:
        sts = x.get("statuses") if "statuses" in x else [x.get("status")]
        items.append({"id": x["id"], "verdict": x["verdict"], "groups": [group(s) for s in sts]})
    return items


def run(a):
    bundle = Path(a.bundle)
    manifest = json.loads((bundle / "manifest.json").read_text())
    extra = dict(h.split(":", 1) for h in a.header) if a.header else {}
    extra = {k.strip(): v.strip() for k, v in extra.items()}
    stop_base = None
    if a.stop_on_diff:
        stop_base = stable_baseline([json.loads(Path(p).read_text()) for p in a.stop_on_diff])
    t0 = time.time()
    items = run_traffic(bundle, a.url, extra, stop_base) if manifest["kind"] == "traffic" else run_kit(bundle, a.url, extra,
                                                                                            manifest)
    res = {"kind": manifest["kind"], "url": a.url, "seconds": round(time.time() - t0, 1), "items": items}
    Path(a.out).write_text(json.dumps(res))
    v = {}
    for it in items:
        v[it["verdict"]] = v.get(it["verdict"], 0) + 1
    print(json.dumps({"items": len(items), "verdicts": v, "seconds": res["seconds"]}, ensure_ascii=False))


# ---------------------------------------------------------------- diff

def sig(it):
    return (it["verdict"], tuple(it["groups"]))


def stable_baseline(origs):
    """Mục có cùng kết quả ở mọi lần chạy bản gốc -> {id: item}."""
    maps = [{it["id"]: it for it in o["items"]} for o in origs]
    out = {}
    for k, it in maps[0].items():
        if all(k in m and sig(m[k]) == sig(it) for m in maps[1:]):
            out[k] = it
    return out


def killed_by(base, mutant):
    """Danh sách id mục phân biệt được mutant (trống = mutant sống)."""
    mm = {it["id"]: it for it in mutant["items"]}
    hits = []
    for k, b in base.items():
        m = mm.get(k)
        if m is None:
            continue
        if b["verdict"] == "PASS" and m["verdict"] in ("FAIL", "BLOCKED"):
            hits.append(k)
            continue
        if len(b["groups"]) != len(m["groups"]) or any(x != y for x, y in zip(b["groups"], m["groups"])):
            hits.append(k)
    return hits


def diff(a):
    files = [json.loads(Path(p).read_text()) for p in a.files]
    origs, mutant = files[:-1], files[-1]
    base = stable_baseline(origs)
    hits = killed_by(base, mutant)
    print(json.dumps({"killed": bool(hits), "stable_items": len(base), "items": len(origs[0]["items"]),
                      "killing_items": len(hits)}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("case_dir")
    e.add_argument("-o", "--out", required=True)
    e.add_argument("--kind", choices=["auto", "traffic"], default="auto",
                   help="traffic: ép dùng traffic làm testware (mốc công cụ)")
    r = sub.add_parser("run")
    r.add_argument("bundle")
    r.add_argument("--url", required=True)
    r.add_argument("--header", action="append", help="header thêm cho mọi request, vd 'X-Bench-Internal: 1'")
    r.add_argument("-o", "--out", required=True)
    r.add_argument("--stop-on-diff", nargs="+", metavar="GỐC.json",
                   help="gói traffic: dừng ngay khi một mục ổn định của các lần chạy gốc này đổi kết quả")
    d = sub.add_parser("diff")
    d.add_argument("files", nargs="+", help="các lần chạy bản gốc rồi lần chạy mutant (cuối)")
    a = ap.parse_args()
    {"export": export, "run": run, "diff": diff}[a.cmd](a)


if __name__ == "__main__":
    main()
