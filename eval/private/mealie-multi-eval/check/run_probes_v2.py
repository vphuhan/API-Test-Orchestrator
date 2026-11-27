"""Probe cho 22 lỗi thêm ngày 26/11, mỗi lỗi từ 1 đến 2 biến thể. Chạy sau run_probes.py và run_variants.py,
ghi tiếp vào logfile proxy MEALIE_LOG. Tự tạo tiền đề, không ghim UUID. Phần xóa người dùng đặt cuối vì
trên build lỗi nó để lại công thức mồ côi làm hỏng danh sách công thức."""
import io, json, os, struct, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile, zlib
from pathlib import Path

CASE = Path(__file__).resolve().parents[3] / "cases/mealie-multi-eval"
TOKENS = json.loads((CASE / "env/tokens.json").read_text())
BASE = os.environ.get("MEALIE_BASE", "http://127.0.0.1:18027")
q = urllib.parse.quote


def send(method, path, token, data=None, ctype="application/json"):
    headers = {"Content-Type": ctype}
    if token:
        headers["Authorization"] = "Bearer " + token
    r = urllib.request.Request(BASE + path, method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            code, raw = x.status, x.read()
    except urllib.error.HTTPError as x:
        code, raw = x.code, x.read()
    print(method, path[:100], code)
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, None


def req(method, path, who="admin", body=None):
    return send(method, path, TOKENS.get(who, who), None if body is None else json.dumps(body).encode())


def multipart(method, path, who, fields, files):
    b = uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (name, content, ct) in files.items():
        out += (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                f"Content-Type: {ct}\r\n\r\n").encode() + content + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return send(method, path, TOKENS.get(who, who), out, f"multipart/form-data; boundary={b}")


def png():
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b""))


LOG = os.environ.get("MEALIE_LOG")
if LOG:
    urllib.request.urlopen(urllib.request.Request(BASE + "/__bench__/logfile", data=LOG.encode(), method="POST")).read()

me = {w: req("GET", "/api/users/self", w)[1] for w in ("admin", "alice", "bob", "limited")}


def new_recipe(name, who="admin"):
    slug = req("POST", "/api/recipes", who, {"name": name})[1]
    return req("GET", f"/api/recipes/{slug}", who)[1]


# công thức chưa nấu có trong danh sách, rồi lọc theo lần nấu
req("GET", "/api/recipes?perPage=-1")
for flt in ('lastMade < "2031-01-01"', 'lastMade <= "2032-06-01T00:00:00Z"'):
    req("GET", "/api/recipes?perPage=-1&queryFilter=" + q(flt))

# nguyên liệu trùng, thêm vào danh sách mua sắm với hệ số
rec = new_recipe("Probe Double Flour")
row = {"quantity": 2, "note": "probe flour", "disableAmount": False}
rec["settings"]["disableAmount"] = False
rec["recipeIngredient"] = [{**row, "referenceId": str(uuid.uuid4())} for _ in range(2)]
req("PUT", f"/api/recipes/{rec['slug']}", body=rec)
for scale in (3, 2):
    lst = req("POST", "/api/households/shopping/lists", body={"name": f"probe scale {scale}"})[1]
    req("POST", f"/api/households/shopping/lists/{lst['id']}/recipe",
        body=[{"recipeId": rec["id"], "recipeIncrementQuantity": scale}])

# trùng tên quá mười lần
for _ in range(13):
    req("POST", "/api/recipes", body={"name": "Probe Same Name"})

# nhãn không tồn tại
for _ in range(2):
    req("GET", f"/api/groups/labels/{uuid.uuid4()}")

# mục mua sắm của household khác (sửa, xóa, cả bulk và đơn)
lst = req("POST", "/api/households/shopping/lists", "alice", {"name": "probe owner"})[1]


def item(note):
    return req("POST", "/api/households/shopping/items", "alice",
               {"shoppingListId": lst["id"], "note": note})[1]["createdItems"][0]


a, b, c = item("mine a"), item("mine b"), item("mine c")
req("PUT", "/api/households/shopping/items", "bob", [{**a, "note": "changed"}])
req("PUT", f"/api/households/shopping/items/{b['id']}", "bob", {**b, "note": "changed"})
req("DELETE", f"/api/households/shopping/items?ids={c['id']}", "bob")
req("DELETE", f"/api/households/shopping/items/{a['id']}", "bob")

# bước làm thiếu ingredientReferences
rec = new_recipe("Probe Steps")
req("PATCH", f"/api/recipes/{rec['slug']}", body={"recipeInstructions": [{"text": "only text"}]})
req("PATCH", f"/api/recipes/{rec['slug']}", body={"recipeInstructions": [{"title": "t", "text": "one"}, {"text": "two"}]})

# zip phải theo mặc định công khai của household
for who, public in (("alice", False), ("bob", False)):
    prefs = req("GET", "/api/households/preferences", who)[1]
    req("PUT", "/api/households/preferences", who, {**prefs, "recipePublic": public})
    src = new_recipe(f"Probe Zip Source {who}", who)
    src["settings"]["public"] = True
    src["name"] = f"Probe Zipped {who}"
    src.pop("id")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("probe.json", json.dumps(src))
    slug = multipart("POST", "/api/recipes/create/zip", who, {}, {"archive": ("p.zip", buf.getvalue(), "application/zip")})[1]
    if isinstance(slug, str):
        req("GET", f"/api/recipes/{slug}", who)
    req("PUT", "/api/households/preferences", who, prefs)

# đánh giá của người khác
rec = new_recipe("Probe Rated", "alice")
req("POST", f"/api/users/{me['alice']['id']}/ratings/{rec['slug']}", "alice", {"rating": 4, "isFavorite": True})
for who in ("bob", "limited"):
    req("GET", f"/api/users/{me['alice']['id']}/ratings", who)
    req("GET", f"/api/users/{me['alice']['id']}/favorites", who)

# ảnh và tệp đính kèm từ household khác khi chủ cho phép sửa
prefs = req("GET", "/api/households/preferences", "alice")[1]
req("PUT", "/api/households/preferences", "alice", {**prefs, "lockRecipeEditsFromOtherHouseholds": False})
rec = new_recipe("Probe Open Edit", "alice")
multipart("PUT", f"/api/recipes/{rec['slug']}/image", "bob", {"extension": "png"}, {"image": ("p.png", png(), "image/png")})
multipart("POST", f"/api/recipes/{rec['slug']}/assets", "bob", {"name": "n", "icon": "mdi-file", "extension": "txt"},
          {"file": ("n.txt", b"x", "text/plain")})
req("PUT", "/api/households/preferences", "alice", prefs)

# tệp đính kèm phải trả dạng attachment
rec = new_recipe("Probe Asset")
for ext in ("html", "txt"):
    asset = multipart("POST", f"/api/recipes/{rec['slug']}/assets", "admin",
                      {"name": f"a-{ext}", "icon": "mdi-file", "extension": ext},
                      {"file": (f"a.{ext}", b"<b>x</b>", "text/plain")})[1]
    req("GET", f"/api/media/recipes/{rec['id']}/assets/{asset['fileName']}")

# token tải tệp tùy ý
for who, target in (("admin", "/app/data/.secret"), ("limited", "/app/data/mealie.log")):
    req("GET", "/api/recipes/bulk-actions/export/download?path=" + q(target), who)

# bình luận trắng
rec = new_recipe("Probe Comment")
for text in ("   ", "\n\t"):
    req("POST", "/api/comments", body={"recipeId": rec["id"], "text": text})

# sự kiện timeline không gửi timestamp
time.sleep(5)
for subject in ("one", "two"):
    req("POST", "/api/recipes/timeline/events", body={"recipeId": rec["id"], "subject": subject, "eventType": "info"})

# tải lên backup
for name in ("probe-a.zip", "probe-b.zip"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("database.json", "{}")
    multipart("POST", "/api/admin/backups/upload", "admin", {}, {"archive": (name, buf.getvalue(), "application/zip")})


# nhập JSON
def imp(name, extra, html=False):
    data = {"@context": "https://schema.org", "@type": "Recipe", "name": name,
            "recipeIngredient": ["1 egg"], "recipeInstructions": ["mix"], **extra}
    text = json.dumps(data)
    if html:
        text = f'<html><head><script type="application/ld+json">{text}</script></head><body></body></html>'
    code, slug = req("POST", "/api/recipes/create/html-or-json", body={"data": text})
    if isinstance(slug, str):
        req("GET", f"/api/recipes/{slug}")


imp("Probe Empty Desc", {"description": []})
imp("Probe Empty Yield", {"recipeYield": []}, html=True)
step = {"@type": "HowToSection", "itemListElement": [{"@type": "HowToStep", "text": "go"}]}
imp("Probe Section", {"recipeInstructions": [{"@type": "HowToSection", "name": "empty"}, step]})
imp("Probe Sodium", {"nutrition": {"@type": "NutritionInformation", "sodiumContent": "trace g", "calories": "10 kcal"}})
imp("Probe Cholesterol", {"nutrition": {"@type": "NutritionInformation", "cholesterolContent": "negligible g"}})
imp("Probe Text Node", {"recipeIngredient": [{"@type": "PronounceableText", "textValue": "1 cup flour"}]})
imp("Probe Weeks", {"totalTime": "P1W", "prepTime": "P2W"})
imp("Probe Weeks Html", {"totalTime": "P3W"}, html=True)

# xóa người dùng (cuối cùng). Case tắt đăng nhập mật khẩu nên chỉ tài khoản có token sẵn mới tạo được dữ liệu riêng.
def delete(who):
    return req("DELETE", f"/api/admin/users/{me[who]['id']}")


def items(path, who):
    return [i for i in req("GET", path + "?perPage=-1", who)[1]["items"] if i.get("userId") in (None, me[who]["id"])]


# người vừa đánh giá vừa yêu thích
rec = new_recipe("Probe Delete Rated", "admin")
req("POST", f"/api/users/{me['alice']['id']}/ratings/{rec['slug']}", "alice", {"rating": 5, "isFavorite": True})
delete("alice")
# người có nhiều mục meal plan và shopping list
for day in ("2031-01-01", "2031-01-02"):
    req("POST", "/api/households/mealplans", "limited", {"date": day, "entryType": "dinner", "title": "probe"})
for name in ("probe limited 1", "probe limited 2"):
    req("POST", "/api/households/shopping/lists", "limited", {"name": name})
delete("limited")
# người sở hữu công thức, đã dọn dữ liệu chặn xóa
new_recipe("Probe Orphan", "bob")
for r in req("GET", "/api/users/self/ratings", "bob")[1]["ratings"]:
    req("DELETE", f"/api/users/{me['bob']['id']}/favorites/{r['recipeId']}", "bob")
for path in ("/api/households/mealplans", "/api/households/shopping/lists"):
    for i in items(path, "bob"):
        req("DELETE", f"{path}/{i['id']}", "bob")
delete("bob")
req("GET", "/api/recipes?perPage=-1")
req("GET", "/api/recipes?search=probe")
req("GET", "/api/recipes/suggestions?limit=20")
req("POST", "/api/households/mealplans/random", body={"date": "2031-02-01", "entryType": "dinner"})
if LOG:
    urllib.request.urlopen(urllib.request.Request(BASE + "/__bench__/logfile", data=b"", method="POST")).read()
