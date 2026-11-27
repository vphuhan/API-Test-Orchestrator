"""Biến thể hợp lệ khác giá trị của run_probes.py, để kiểm oracle không khớp riêng giá trị probe (Claude, 21/11).
Chạy sau run_probes.py, ghi tiếp vào logfile proxy MEALIE_LOG. Mỗi request độc lập; lỗi HTTP không dừng script."""
import json, os, urllib.error, urllib.parse, urllib.request
from pathlib import Path
CASE = Path(__file__).resolve().parents[3] / "cases/mealie-multi-eval"
TOKENS = json.loads((CASE / "env/tokens.json").read_text())
BASE = os.environ.get("MEALIE_BASE", "http://127.0.0.1:18027")


def req(method, path, who="admin", body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, method=method, data=data,
                               headers={"Authorization": "Bearer " + TOKENS[who], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            code, raw = x.status, x.read().decode(errors="replace")
    except urllib.error.HTTPError as x:
        code, raw = x.code, x.read().decode(errors="replace")
    print(method, path[:90], code)
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, None


LOG = os.environ.get("MEALIE_LOG")
if LOG:  # run_probes.py tắt ghi log ở cuối: bật lại cùng file
    urllib.request.urlopen(urllib.request.Request(BASE + "/__bench__/logfile", data=LOG.encode(), method="POST")).read()
q = urllib.parse.quote
_, rs = req("GET", "/api/recipes?perPage=-1")
by = {r["name"]: r for r in rs["items"]}
_, tags = req("GET", "/api/organizers/tags?perPage=-1")
tid = {t["name"]: t["id"] for t in tags["items"]}
# danh sách lọc theo quan hệ: tham số tags lặp, queryFilter phân trang thường
req("GET", f"/api/recipes?tags={tid['Quick']}&tags={tid['Vegetarian']}&perPage=-1")
req("GET", "/api/recipes?page=1&perPage=50&queryFilter=" + q('tags.name IN ["Quick", "Vegetarian"]'))
# parser: số đứng một mình, endpoint số nhiều, parser mặc định
req("POST", "/api/parser/ingredient", body={"parser": "brute", "ingredient": "5"})
req("POST", "/api/parser/ingredients", body={"parser": "brute", "ingredients": ["2", "3 eggs"]})
req("POST", "/api/parser/ingredient", body={"ingredient": "1 cup sugar, for the topping"})
req("POST", "/api/parser/ingredients", body={"parser": "nlp", "ingredients": ["100 g butter for greasing the pan"]})
# cập nhật công thức: organizer mới không có id (tag, category, tool), PUT đầy đủ, khóa snake_case
slug = by["Garlic Butter Chicken"]["slug"]
_, full = req("GET", f"/api/recipes/{slug}")
req("PATCH", f"/api/recipes/{slug}", body={"tags": full["tags"] + [{"name": "Weeknight"}]})
req("PATCH", f"/api/recipes/{slug}", body={"recipeCategory": full["recipeCategory"] + [{"name": "Brunch", "slug": "brunch"}]})
_, full = req("GET", f"/api/recipes/{slug}")
full2 = dict(full); full2["tools"] = full["tools"] + [{"name": "Grill Pan"}]
req("PUT", f"/api/recipes/{slug}", body=full2)
_, full = req("GET", f"/api/recipes/{slug}")
ings = [{k: v for k, v in i.items() if k != "referenceId"} for i in full["recipeIngredient"]]
req("PUT", f"/api/recipes/{slug}", body={**full, "recipeIngredient": ings})
req("PATCH", f"/api/recipes/{slug}", body={"recipeIngredient": [{**i, "referenceId": None} for i in ings]})
# tên không tạo được slug
for name in ["???", "---", "🍕🍕"]:
    req("POST", "/api/recipes", body={"name": name})
# URL action có scheme chạy script
for url in ["JavaScript:alert(document.domain)", "  data:text/html,<b>x</b>", "vbscript:msgbox(1)"]:
    req("POST", "/api/households/recipe-actions", body={"actionType": "link", "title": "v", "url": url})
# lời mời bằng tài khoản khác có quyền mời
req("POST", "/api/households/invitations", who="bob", body={"uses": 1})
# thêm công thức hộ khác vào danh sách của mình (fixture có sẵn)
_, lists = req("GET", "/api/households/shopping/lists", who="alice")
req("POST", f"/api/households/shopping/lists/{lists['items'][0]['id']}/recipe/{by['Butter Cake']['id']}", who="alice",
    body={"recipeIncrementQuantity": 1})
# 24/11: endpoint bulk thêm công thức hộ khác (body là mảng, không kèm recipeIngredients)
_, me = req("GET", "/api/users/self", who="alice")
_, seen = req("GET", "/api/recipes?perPage=-1", who="alice")
other = [r for r in seen["items"] if r.get("householdId") != me.get("householdId") and r["name"] != "Butter Cake"]
req("POST", f"/api/households/shopping/lists/{lists['items'][-1]['id']}/recipe", who="alice",
    body=[{"recipeId": other[0]["id"], "recipeIncrementQuantity": 2}])
# 24/11: lọc công thức theo cookbook (bộ lọc lưu sẵn), lấy tất cả
_, books = req("GET", "/api/households/cookbooks?perPage=-1")
for b in books["items"]:
    req("GET", f"/api/recipes?cookbook={b['slug']}&perPage=-1")
# admin xóa công thức có sẵn của hộ khác (đặt cuối)
req("GET", "/api/users/self")
req("DELETE", f"/api/recipes/{by['Tomato Toast']['slug']}")
if LOG:
    urllib.request.urlopen(urllib.request.Request(BASE + "/__bench__/logfile", data=b"", method="POST")).read()
