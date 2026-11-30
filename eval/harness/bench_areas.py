#!/usr/bin/env python3
"""Xếp hạng area cho bench v2 theo thay đổi source giữa hai bản phát hành công khai (docs/features/F41-bench-v2.md mục 2.2). 0 token.

    python3 eval/harness/bench_areas.py --spec <openapi.json> --old <src bản cũ> --new <src bản vá> \
        --exclude households-shopping-lists,recipe-comments,households-cookbooks --out eval/bench/<case>/areas-rank.json

Không đọc source của case (có bản vá cài lỗi) hay `eval/private`. Source lấy từ image chính thức, ví dụ:
    id=$(docker create <image>); docker cp $id:<site-packages>/<pkg> <dir>; docker rm $id

Cách gắn file vào area (chung cho FastAPI, không mang tên riêng của case):
- File route khai báo `APIRouter(..., tags=[...])`: gắn vào area theo tag (area không sizing có id là slug của tag).
  Không có tag thì khớp `prefix=` của router với path của operation.
- File được file route import (một mức, cùng package): chia đều điểm cho mọi area import nó.
Điểm của area: số dòng đổi (thêm cộng bớt) trong các file đó, và số dòng đổi chạm từ khóa về quyền hoặc phạm vi sở hữu.
Xếp theo `own_authz`: dòng đổi về quyền trong file riêng của area (dùng chung bởi tối đa `--own-max` area), vì file
dùng chung (schema, repo chung) cộng đều cho mọi area và không phân biệt.
"""
import argparse
import ast
import difflib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qadept.planning import areas as pa  # noqa: E402
from qadept.planning import spec as specmod  # noqa: E402

# Từ khóa chung về kiểm tra quyền và phạm vi sở hữu; không chứa tên trường hay path riêng của một case.
AUTHZ = re.compile(r"owner|permission|perm_|authori[sz]|forbidden|unauthori[sz]ed|status\.HTTP_40[134]|"
                   r"current_user|user_id|group_id|household_id|tenant|scope|is_admin|admin|private|public|"
                   r"can_[a-z]+|access|policy|role", re.I)


def changed_lines(old: Path, new: Path):
    """Danh sách dòng đổi (không tính dòng trống) giữa hai file; file chỉ có ở một bên thì mọi dòng đều đổi."""
    a = old.read_text(errors="replace").splitlines() if old.exists() else []
    b = new.read_text(errors="replace").splitlines() if new.exists() else []
    out = []
    for line in difflib.unified_diff(a, b, lineterm="", n=0):
        if line.startswith(("+++", "---", "@@")):
            continue
        if line[:1] in "+-" and line[1:].strip():
            out.append(line)
    return out


def router_info(path: Path):
    """(tags, prefixes, imports cùng package) của một file route, đọc bằng AST."""
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return [], [], []
    tags, prefixes, imports = [], [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "APIRouter":
            for kw in node.keywords:
                if kw.arg == "tags" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    tags += [e.value for e in kw.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    prefixes.append(kw.value.value)
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return tags, prefixes, imports


def module_file(root: Path, pkg: str, module: str):
    if not module.startswith(pkg + "."):
        return None
    rel = Path(*module.split(".")[1:])
    for cand in (root / rel.with_suffix(".py"), root / rel / "__init__.py"):
        if cand.exists():
            return cand
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--old", required=True, help="thư mục package bản cũ")
    ap.add_argument("--new", required=True, help="thư mục package bản vá")
    ap.add_argument("--routes", default="routes", help="thư mục route trong package")
    ap.add_argument("--exclude", default="", help="area đã vắt kiệt, phân tách bằng dấu phẩy")
    ap.add_argument("--min-ops", type=int, default=5)
    ap.add_argument("--max-ops", type=int, default=15)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--own-max", type=int, default=2, help="file dùng chung bởi tối đa chừng này area thì tính là riêng")
    ap.add_argument("--out")
    a = ap.parse_args()
    old, new = Path(a.old), Path(a.new)
    pkg = _package_name(old)

    built = pa.build(specmod.operations(specmod.load(a.spec)))
    by_slug = {aid: ar for aid, ar in built.items()}
    exclude = {x for x in a.exclude.split(",") if x}

    file_areas = defaultdict(set)   # file tương đối -> area
    route_files = sorted((old / a.routes).rglob("*.py")) + sorted((new / a.routes).rglob("*.py"))
    for f in route_files:
        base = old if old in f.parents else new
        rel = f.relative_to(base)
        tags, prefixes, imports = router_info(f)
        hit = {pa.slug(t) for t in tags if pa.slug(t) in by_slug}
        if not tags and prefixes:   # có tag mà không khớp area nào (ví dụ route admin) thì không đoán theo prefix
            for aid, ar in by_slug.items():
                paths = [o.split(" ", 1)[1] for o in ar["operations"]]
                if any(p.rstrip("/") and any(pp.find(p.rstrip("/")) >= 0 for pp in paths) for p in prefixes):
                    hit.add(aid)
        if not hit:
            continue
        file_areas[str(rel)] |= hit
        for m in imports:
            mf = module_file(base, pkg, m)
            if mf and a.routes not in mf.relative_to(base).parts[:1]:
                file_areas[str(mf.relative_to(base))] |= hit

    score = defaultdict(lambda: {"lines": 0.0, "authz": 0.0, "own_authz": 0, "files": []})
    for rel, ars in file_areas.items():
        ch = changed_lines(old / rel, new / rel)
        if not ch:
            continue
        az = sum(1 for line in ch if AUTHZ.search(line))
        w = 1.0 / len(ars)
        for aid in ars:
            s = score[aid]
            s["lines"] += len(ch) * w
            s["authz"] += az * w
            if len(ars) <= a.own_max:
                s["own_authz"] += az
            s["files"].append({"file": rel, "lines": len(ch), "authz": az, "shared_by": len(ars)})

    rows = []
    for aid, ar in built.items():
        s = score.get(aid, {"lines": 0.0, "authz": 0.0, "own_authz": 0, "files": []})
        n = len(ar["operations"])
        rows.append({"area": aid, "operations": n, "lines": round(s["lines"], 1), "authz": round(s["authz"], 1), "own_authz": s["own_authz"],
                     "eligible": a.min_ops <= n <= a.max_ops and aid not in exclude,
                     "excluded": aid in exclude,
                     "files": sorted(s["files"], key=lambda x: -x["authz"])})
    rows.sort(key=lambda r: (-r["own_authz"], -r["authz"], -r["lines"]))
    print(f"{'area':42} {'op':>3} {'dòng đổi':>9} {'quyền':>7} {'quyền riêng':>11}  chọn được")
    for r in rows[: a.top * 2]:
        flag = "có" if r["eligible"] else ("đã vắt kiệt" if r["excluded"] else "không (số op)")
        print(f"{r['area']:42} {r['operations']:>3} {r['lines']:>9} {r['authz']:>7} {r['own_authz']:>11}  {flag}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"spec": a.spec, "old": str(old), "new": str(new), "authz_regex": AUTHZ.pattern,
                                           "areas": rows}, ensure_ascii=False, indent=1) + "\n")


def _package_name(root: Path):
    """Tên package: từ `from <pkg>.` xuất hiện nhiều nhất trong source."""
    counts = defaultdict(int)
    for f in list(root.rglob("*.py"))[:400]:
        for m in re.findall(r"^from (\w+)\.", f.read_text(errors="replace"), re.M):
            counts[m] += 1
    return max(counts, key=counts.get) if counts else root.name


if __name__ == "__main__":
    main()
