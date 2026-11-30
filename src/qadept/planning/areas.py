"""Dựng area từ tag của spec (docs/features/F04-skeleton-units.md), rồi gộp hoặc tách cho vừa cỡ (F12, `size`)."""
import os
import re


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "root"


def _fallback(path, prefix):
    rest = path[len(prefix):].strip("/") if path.startswith(prefix) else path.strip("/")
    first = rest.split("/", 1)[0] if rest else ""
    return "path-" + slug(first.strip("{}") or "root")


def build(ops):
    """{area_id: {"id", "name", "operations": ["METHOD /path", ...]}}; mỗi operation thuộc đúng một area."""
    # Phần chung của mọi path (ví dụ /api). Nếu chính nó là path của một operation thì nó là resource, không phải tiền tố.
    paths = {o.path for o in ops}
    prefix = os.path.commonpath(sorted(paths)) if len(paths) > 1 else ""
    if prefix in paths:
        prefix = prefix.rsplit("/", 1)[0]
    areas = {}
    for o in ops:
        name = o.tags[0] if o.tags else _fallback(o.path, prefix)
        aid = slug(name)
        a = areas.setdefault(aid, {"id": aid, "name": name, "operations": []})
        a["operations"].append(o.subject)
    return areas


MIN_OPS, MAX_OPS = 5, 15


def _common_prefix(paths):
    paths = sorted(set(paths))
    if len(paths) < 2:
        return paths[0].rsplit("/", 1)[0] if paths else ""
    pre = os.path.commonpath(paths)
    return pre.rsplit("/", 1)[0] if pre in paths else pre


def _family(area, prefix):
    """Họ của area: từ đầu của tag (`Họ: Tên`, `Họ Tên`); không có thì đoạn path đầu sau phần chung."""
    name = area["name"]
    m = re.match(r"^\s*([^:\s]+)\s*[:\s]\s*\S", name)
    if m:
        return slug(m.group(1))
    first = area["operations"][0].split(" ", 1)[1]
    return _fallback(first, prefix)


def _split(area):
    """Tách thành khoảng ceil(n / MAX_OPS) phần đều nhau. Nhóm theo đoạn path đầu sau phần chung của area; đoạn là tham số
    (`{id}`) thuộc nhóm của chính collection, nên collection và path chi tiết của một resource nằm chung phần. Nhóm lớn
    hơn MAX_OPS thì cắt theo độ sâu path rồi theo path (collection, chi tiết đứng đầu)."""
    ops = area["operations"]
    paths = sorted({o.split(" ", 1)[1] for o in ops})
    pre = os.path.commonpath(paths) if len(paths) > 1 else paths[0]
    groups = {}
    for o in ops:
        rest = o.split(" ", 1)[1][len(pre):].strip("/")
        first = rest.split("/", 1)[0] if rest else ""
        groups.setdefault("" if first.startswith("{") else first, []).append(o)
    k = -(-len(ops) // MAX_OPS)
    target = -(-len(ops) // k)
    parts, cur = [], []
    for g in sorted(groups):
        items = sorted(groups[g], key=lambda o: (o.split(" ", 1)[1].count("/"), o.split(" ", 1)[1], o))
        while len(items) > MAX_OPS:
            parts.append(items[:MAX_OPS])
            items = items[MAX_OPS:]
        if cur and len(cur) + len(items) > MAX_OPS:
            parts.append(cur)
            cur = []
        cur += items
        if len(cur) >= target:
            parts.append(cur)
            cur = []
    if cur:
        if parts and len(parts[-1]) + len(cur) <= MAX_OPS:
            parts[-1] += cur
        else:
            parts.append(cur)
    return [{"id": f"{area['id']}-{i}", "name": f"{area['name']} ({i}/{len(parts)})", "operations": p,
             "parts": [area["id"]]} for i, p in enumerate(parts, 1)]


def _tok(x):
    x = re.sub(r"[^a-z0-9]", "", x.lower())
    return x[:-3] + "y" if x.endswith("ies") else x[:-1] if x.endswith("s") and not x.endswith("ss") else x


def edges(ops, built):
    """F29: cạnh nối giữa các area theo tag. A nối B khi operation của A có trường tham chiếu (`...Id`, không phải trường
    phạm vi) hoặc đoạn path trỏ tới resource chính của B (đoạn path cuối không phải tham số của các collection của B).
    Trả {(a, b): số lần} với a < b. Không dùng tên riêng của case."""
    from .units import ref_fields
    area_of = {o: aid for aid, a in built.items() for o in a["operations"]}
    res = {}
    for aid, a in built.items():
        toks = set()
        for o in a["operations"]:
            segs = [x for x in o.split(" ", 1)[1].strip("/").split("/") if x]
            for i, sg in enumerate(segs):
                if not sg.startswith("{") and (i + 1 == len(segs) or segs[i + 1].startswith("{")):
                    toks.add(_tok(sg))
        res[aid] = toks - {"api", "v1", "v2", "v3", ""}
    owner = {}
    for aid, toks in res.items():
        for t in toks:
            owner.setdefault(t, set()).add(aid)
    out = {}
    for o in ops:
        a = area_of.get(o.subject)
        if not a:
            continue
        refs = {_tok(re.sub(r"(?i)_?ids?$", "", f.split(".")[-1])) for f in ref_fields(list(o.body_fields) + list(o.response_fields))}
        segs = {_tok(x) for x in o.path.strip("/").split("/") if x and not x.startswith("{")}
        for t in refs | segs:
            for b in owner.get(t, ()):
                if b != a:
                    k = tuple(sorted((a, b)))
                    out[k] = out.get(k, 0) + 1
    return out


def cut_edges(edge_map, final):
    """Số cạnh (đếm theo lần) giữa hai area theo tag bị đặt ở hai area khác nhau sau khi gộp, tách."""
    where = {}
    for fid, a in final.items():
        for pp in a.get("parts", [fid]):
            where.setdefault(pp, set()).add(fid)
    return sum(n for (a, b), n in edge_map.items() if not (where.get(a, {a}) & where.get(b, {b})))


def size(built, ops=None):
    """Area theo tag thành area 5 đến 15 operation (F12 mục 2.1). Trả {area_id: {"id", "name", "operations", "parts"}}.
    `parts` là id các area theo tag nằm trong area này. `ops` (F29): có thì area nhỏ lẻ loi ưu tiên gộp vào area có
    cạnh nối với nó (trường tham chiếu, path), rồi mới tới area cùng họ."""
    em = edges(ops, built) if ops else {}
    def link(a, host):
        return sum(em.get(tuple(sorted((a, pp))), 0) for pp in host["parts"])
    paths = [o.split(" ", 1)[1] for a in built.values() for o in a["operations"]]
    prefix = _common_prefix(paths)
    out, small = {}, {}
    for aid in sorted(built):
        a = built[aid]
        if len(a["operations"]) > MAX_OPS:
            for part in _split(a):
                out[part["id"]] = part
        elif len(a["operations"]) < MIN_OPS:
            small.setdefault(_family(a, prefix), []).append(a)
        else:
            out[aid] = {**a, "parts": [aid]}
    fam_of = {aid: _family(a, prefix) for aid, a in built.items()}
    for fam, members in sorted(small.items()):
        if len(members) == 1:
            a = members[0]
            # lẻ loi trong họ: nhập vào area nhỏ nhất cùng họ nếu vẫn không quá MAX_OPS, ngược lại để nguyên
            host = sorted((x for x in out.values() if all(fam_of.get(pp) == fam for pp in x["parts"])
                           and len(x["operations"]) + len(a["operations"]) <= MAX_OPS),
                          key=lambda x: (-link(a["id"], x), len(x["operations"]), x["id"]))
            if em:  # F29: area có cạnh nối nhiều nhất, khác họ cũng được, nếu nối mạnh hơn host cùng họ
                linked = sorted((x for x in out.values() if len(x["operations"]) + len(a["operations"]) <= MAX_OPS
                                 and link(a["id"], x) > 0),
                                key=lambda x: (-link(a["id"], x), len(x["operations"]), x["id"]))
                if linked and (not host or link(a["id"], linked[0]) > link(a["id"], host[0])):
                    host = linked
            if host:
                h = host[0]
                out[h["id"]] = {**h, "name": f"{h['name']}, {a['name']}",
                                "operations": h["operations"] + a["operations"], "parts": h["parts"] + [a["id"]]}
            else:
                out[a["id"]] = {**a, "parts": [a["id"]]}
            continue
        bins, cur = [], []
        for a in members:
            if cur and sum(len(x["operations"]) for x in cur) + len(a["operations"]) > MAX_OPS:
                bins.append(cur)
                cur = []
            cur.append(a)
            if sum(len(x["operations"]) for x in cur) >= MIN_OPS:
                bins.append(cur)
                cur = []
        if cur:
            if bins and sum(len(x["operations"]) for x in bins[-1]) + sum(len(x["operations"]) for x in cur) <= MAX_OPS:
                bins[-1] += cur
            else:
                bins.append(cur)
        for i, b in enumerate(bins, 1):
            if len(b) == 1:
                out[b[0]["id"]] = {**b[0], "parts": [b[0]["id"]]}
                continue
            gid = f"{fam}-group-{i}"
            out[gid] = {"id": gid, "name": ", ".join(x["name"] for x in b),
                        "operations": [o for x in b for o in x["operations"]], "parts": [x["id"] for x in b]}
    return out
