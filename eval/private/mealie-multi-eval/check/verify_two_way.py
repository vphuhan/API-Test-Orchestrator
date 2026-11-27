"""Kiểm hai chiều mealie-multi-eval qua harness: build lỗi rồi build vá (compose.fixed.yml), cùng run_probes.py, run_variants.py rồi run_probes_v2.py (lỗi thêm 26/11).
Chạy từ bench/: python3 build/mealie-multi-eval/check/verify_two_way.py
Tạm đổi `compose:` trong case.yaml khi dựng build vá, luôn trả lại bản gốc. Ghi traffic vào check/traffic-proxy-*.jsonl."""
import json, os, shutil, subprocess, sys
from pathlib import Path
BENCH = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BENCH / "harness"))
import bench  # noqa: E402
CASE = BENCH / "cases" / "mealie-multi-eval"; CHECK = Path(__file__).resolve().parent
# 26/11: đặt MEALIE_VERIFY_PORT để dựng stack riêng (case tạm, dùng chung env) khi stack của case đang chạy.
PORT = os.environ.get("MEALIE_VERIFY_PORT")
CID = "mealie-multi-eval"
if PORT:
    CID = "zz-mealie-verify"
    tmp = BENCH / "cases" / CID; tmp.mkdir()
    (tmp / "env").symlink_to(CASE / "env"); (tmp / "oracle").symlink_to(CASE / "oracle")
    text = (CASE / "case.yaml").read_text()
    text = text.replace("id: mealie-multi-eval", f"id: {CID}").replace("proxy_port: 18027", f"proxy_port: {PORT}")
    (tmp / "case.yaml").write_text(text); CASE = tmp
yaml_path = CASE / "case.yaml"; orig = yaml_path.read_text()
oracle = bench.load_oracle(bench.load_case(CID))
out = {}
try:
    for build, compose in (("bug", "env/compose.yml"), ("fixed", "env/compose.fixed.yml")):
        yaml_path.write_text(orig.replace("compose: env/compose.yml", f"compose: {compose}"))
        run = lambda *a: subprocess.run([sys.executable, "harness/bench.py", *a, CID], cwd=BENCH, check=True)
        run("up")
        log = f"mealie-verify-{build}.jsonl"
        (bench.RESULTS / log).unlink(missing_ok=True)
        env = {**os.environ, "MEALIE_LOG": log, "MEALIE_EXCHANGES": str(CHECK / f"exchanges-{build}.json"),
               **({"MEALIE_BASE": f"http://127.0.0.1:{PORT}"} if PORT else {})}
        for script in ("run_probes.py", "run_variants.py", "run_probes_v2.py"):
            subprocess.run([sys.executable, str(CHECK / script)], cwd=CHECK, check=True, env=env, stdout=subprocess.DEVNULL)
        subprocess.run([sys.executable, "harness/bench.py", "down", CID], cwd=BENCH, check=False)
        # proxy đánh số id lại từ 1 mỗi lần một script bật ghi log: đánh số lại để id là duy nhất
        rows = [json.loads(l) for l in (bench.RESULTS / log).read_text().split("\n") if l.strip()]
        (CHECK / f"traffic-proxy-{build}.jsonl").write_text("".join(
            json.dumps({**r, "id": i}, ensure_ascii=False) + "\n" for i, r in enumerate(rows, 1)))
        entries = bench.load_traffic(CHECK / f"traffic-proxy-{build}.jsonl")
        out[build] = {b["id"]: bool(b["classify"](entries)["triggered"]) for b in oracle.BUGS}
        # 24/11: in số request kích hoạt theo từng oracle để so với lần kiểm trước
        print(build, {b["id"]: len(b["classify"](entries)["triggered"]) for b in oracle.BUGS})
finally:
    yaml_path.write_text(orig)
    if PORT:
        shutil.rmtree(CASE)
n = len(oracle.BUGS)
print(f"build lỗi: {sum(out['bug'].values())}/{n} kích hoạt; build vá: {sum(out['fixed'].values())}/{n} kích hoạt")
