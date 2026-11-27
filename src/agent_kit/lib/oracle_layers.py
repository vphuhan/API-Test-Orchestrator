"""Hai lớp oracle của `kit invariants` (docs/04 mục 9.1, chốt 25/11/2026).

- **Lớp giao thức** (`class: protocol`): I7, I8, phần header Content-Type của I2. Quy ước HTTP chung, chạy cố định ở
  mọi mode; vi phạm đã gọi lại được là lỗi.
- **Lớp thiết kế** (`class: design`): I1, I2 phần trường kiểu nội dung, I3, I4, I5, I6, I9, I10, I11, I12. Kỳ vọng phụ
  thuộc thiết kế riêng của service, nên chỉ thành lỗi khi user cấu hình một luật có nguồn.

Chế độ lớp thiết kế (`KIT_DESIGN_LAYER`):
- `suspect` (mặc định): chạy mọi bất biến thiết kế, vi phạm là nghi vấn (`kind: unsure`); vi phạm khớp một luật thì
  thành lỗi có nguồn.
- `rules`: chỉ giữ vi phạm khớp luật; bất biến thiết kế không có luật thì bỏ.
- `off`: tắt cả lớp thiết kế, chỉ còn lớp giao thức.

Luật thiết kế đặt ở `<input>/design-rules.json` (hoặc đường dẫn trong `KIT_DESIGN_RULES`), cùng khuôn với kỳ vọng của
`kit req`:

    [{"id": "DR-1", "invariant": "I5", "resource": "/api/recipes",
      "condition": "sau khi cập nhật công thức", "expected": "đọc lại thấy đúng giá trị vừa gửi",
      "source": "SOURCED: BRD RCP-04", "severity": "medium",
      "options": {"ignore_fields": ["slug"], "computed_fields": ["rating"], "write_only_fields": ["password"]}}]

`resource` là tiền tố path hoặc path template (`/api/recipes/{slug}`); để trống là mọi path. `options` hiện chỉ dùng cho
I5 (xem `invariants.py`).
"""
import json
import os
import re

from kitcore import INPUT, OUT

PROTOCOL_CODES = ("I7", "I8")  # cộng phần header của I2 (vi phạm mang class protocol)
DESIGN_CODES = ("I1", "I2", "I3", "I4", "I5", "I6", "I9", "I10", "I11", "I12")
MODES = ("suspect", "rules", "off")


def design_mode():
    m = os.environ.get("KIT_DESIGN_LAYER", "suspect").strip().lower()
    return m if m in MODES else "suspect"


def load_rules(path=None):
    p = path or os.environ.get("KIT_DESIGN_RULES") or (INPUT / "design-rules.json")
    try:
        data = json.loads(open(p).read())
    except (OSError, ValueError):
        return []
    rules = data.get("rules", []) if isinstance(data, dict) else data
    return [r for r in rules if isinstance(r, dict) and r.get("invariant") and r.get(
        "enabled", True) is not False]


def _template_re(t):
    t = t.split("?")[0].rstrip("/")
    return re.compile("^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(t)) + "(/.*)?$")


def path_matches(path, resource):
    if not resource:
        return True
    path = path.split("?")[0].rstrip("/")
    return bool(_template_re(resource).match(path))


def rules_for(code, rules):
    return [r for r in rules if r.get("invariant") == code]


def i5_options(path, rules):
    """Gộp options của các luật I5 khớp path: tập trường bỏ qua, trường server tính, trường chỉ ghi."""
    out = {"ignore_fields": set(), "computed_fields": set(), "write_only_fields": set()}
    for r in rules_for("I5", rules):
        if path_matches(path, r.get("resource")):
            for k in out:
                out[k].update((r.get("options") or {}).get(k) or [])
    return out


def _violation_path(v, by_id):
    for rid in v.get("request_ids") or []:
        e = by_id.get(rid)
        if e:
            return e["target"].split("?")[0]
    return ""


def apply(res, entries, rules, mode=None):
    """Gắn luật cho vi phạm thiết kế và lọc theo chế độ. Sửa `res` tại chỗ và trả lại nó."""
    mode = mode or design_mode()
    by_id = {e["id"]: e for e in entries}
    for code in DESIGN_CODES:
        r = res.get(code)
        if not r:
            continue
        if mode == "off":
            kept = [v for v in r["violations"] if v.get("class") == "protocol"]
            if code != "I2":
                res[code] = {"n_samples": 0, "violations": [], "disabled": "KIT_DESIGN_LAYER=off"}
                continue
            r["violations"] = kept
            continue
        kept = []
        for v in r["violations"]:
            if v.get("class") == "protocol":
                kept.append(v)
                continue
            path = _violation_path(v, by_id)
            rule = next((x for x in rules_for(code, rules) if path_matches(path, x.get("resource"))), None)
            if rule:
                v.update({"rule": rule.get("id"), "sourced": True,
                          "source": rule.get("source") or f"SOURCED: luật thiết kế {rule.get('id')}",
                          "severity": rule.get("severity"), "expected": rule.get("expected")})
                kept.append(v)
            elif mode == "suspect":
                kept.append(v)
        r["violations"] = kept
        if mode == "rules" and not rules_for(code, rules) and not kept:
            r["disabled"] = "KIT_DESIGN_LAYER=rules, chưa có luật"
    res["_layers"] = {"design_mode": mode, "rules": [x.get("id") for x in rules]}
    return res


def _exact_re(t):
    t = t.split("?")[0].rstrip("/")
    return re.compile("^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(t)) + "$")
