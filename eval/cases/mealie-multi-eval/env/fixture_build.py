# Dữ liệu nền CHUNG cho build Mealie nhiều lỗi (tập eval). Viết theo mô hình dữ liệu Mealie, KHÔNG theo lỗi nào:
# người viết (Claude, phiên dựng hạ tầng) viết file này trước khi có danh sách lỗi. Người chọn lỗi (Codex) được bổ
# sung tiền đề ở cuối file, khối "# --- tiền đề lỗi (Codex) ---", và phải giữ dữ liệu trung tính (không đặt tên gợi ý lỗi).
#
# Chạy bên trong container sut (tools/build_mealie_multi_fixture.sh), gọi http://localhost:9000.
# In ra dòng cuối dạng `TOKENS {...}`: API token dài hạn của từng tài khoản, script build ghi vào case.yaml và service.md.
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = "http://localhost:9000"
PASSWORDS = {"admin": "Admin#Pass12345", "alice": "Alice#Pass12345", "bob": "Bob#Pass1234567",
             "limited": "Limited#Pass123", "nina": "Nina#Pass123456"}


def call(method, path, body=None, token=None, form=None):
    headers = {"Accept": "application/json"}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            print(method, path, r.status)
            return json.loads(t) if t else None
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} -> {e.code} {e.read()[:400]!r}")


def login(username, password):
    return call("POST", "/api/auth/token", form={"username": username, "password": password})["access_token"]


class As:
    """Phiên làm việc của một người dùng."""
    def __init__(self, token):
        self.t = token

    def get(self, p):
        return call("GET", p, token=self.t)

    def post(self, p, b=None):
        return call("POST", p, b if b is not None else {}, token=self.t)

    def put(self, p, b):
        return call("PUT", p, b, token=self.t)

    def patch(self, p, b):
        return call("PATCH", p, b, token=self.t)


# ---------------------------------------------------------------- tài khoản, nhóm, hộ
root = As(login("changeme@example.com", "MyPassword"))
me = root.get("/api/users/self")
home = root.get("/api/groups/self")
root.put(f"/api/admin/groups/{home['id']}", {"id": home["id"], "name": "Home",
                                            "preferences": {"privateGroup": False}})
households = {h["name"]: h for h in root.get("/api/admin/households?perPage=-1")["items"]}
family = households.get("Family") or next(iter(households.values()))
north = root.post("/api/admin/households", {"groupId": home["id"], "name": "North"})
south = root.post("/api/admin/households", {"groupId": home["id"], "name": "South"})
neighbors = root.post("/api/admin/groups", {"name": "Neighbors"})
nb_house = next(h for h in root.get("/api/admin/households?perPage=-1")["items"] if h["groupId"] == neighbors["id"])

root.put(f"/api/admin/users/{me['id']}", {**me, "username": "admin", "fullName": "Admin User",
                                         "email": "admin@example.com", "household": family["name"]})
root.put("/api/users/password", {"currentPassword": "MyPassword", "newPassword": PASSWORDS["admin"]})
root = As(login("admin", PASSWORDS["admin"]))


def new_user(username, full, group, household, **perm):
    body = {"username": username, "fullName": full, "email": f"{username}@example.com",
            "password": PASSWORDS[username], "group": group, "household": household, "admin": False,
            "canInvite": False, "canManage": False, "canManageHousehold": False, "canOrganize": False}
    body.update(perm)
    return root.post("/api/admin/users", body)


u_alice = new_user("alice", "Alice Walker", "Home", "North", canInvite=True, canManage=True,
                   canManageHousehold=True, canOrganize=True)
u_bob = new_user("bob", "Bob Stone", "Home", "South", canInvite=True, canManage=True,
                 canManageHousehold=True, canOrganize=True)
u_limited = new_user("limited", "Lee Limited", "Home", "North")
u_nina = new_user("nina", "Nina Park", "Neighbors", nb_house["name"], canInvite=True, canManage=True,
                  canManageHousehold=True, canOrganize=True)
alice = As(login("alice", PASSWORDS["alice"]))
bob = As(login("bob", PASSWORDS["bob"]))
limited = As(login("limited", PASSWORDS["limited"]))
nina = As(login("nina", PASSWORDS["nina"]))

# ---------------------------------------------------------------- dữ liệu cấp nhóm (Home)
labels = {n: root.post("/api/groups/labels", {"name": n, "color": c}) for n, c in
          [("Produce", "#4CAF50"), ("Dairy", "#2196F3"), ("Bakery", "#FF9800"), ("Pantry", "#795548"),
           ("Meat", "#F44336")]}
units = {}
for name, plural, abbr, frac in [("gram", "grams", "g", False), ("kilogram", "kilograms", "kg", False),
                                 ("milliliter", "milliliters", "ml", False), ("cup", "cups", "c", True),
                                 ("tablespoon", "tablespoons", "tbsp", True), ("teaspoon", "teaspoons", "tsp", True),
                                 ("piece", "pieces", "pc", False), ("pinch", "pinches", "", False)]:
    units[name] = root.post("/api/units", {"name": name, "pluralName": plural, "abbreviation": abbr,
                                           "fraction": frac, "useAbbreviation": bool(abbr)})
foods = {}
for name, plural, label in [("flour", None, "Pantry"), ("sugar", None, "Pantry"), ("salt", None, "Pantry"),
                            ("butter", None, "Dairy"), ("milk", None, "Dairy"), ("egg", "eggs", "Dairy"),
                            ("tomato", "tomatoes", "Produce"), ("onion", "onions", "Produce"),
                            ("garlic", None, "Produce"), ("basil", None, "Produce"), ("olive oil", None, "Pantry"),
                            ("spaghetti", None, "Pantry"), ("chicken breast", "chicken breasts", "Meat"),
                            ("rice", None, "Pantry"), ("bread", None, "Bakery"), ("parmesan", None, "Dairy")]:
    body = {"name": name, "labelId": labels[label]["id"]}
    if plural:
        body["pluralName"] = plural
    foods[name] = root.post("/api/foods", body)
root.put(f"/api/foods/{foods['olive oil']['id']}", {**foods["olive oil"], "aliases": [{"name": "evoo"}]})

cats = {n: root.post("/api/organizers/categories", {"name": n}) for n in
        ["Breakfast", "Dinner", "Dessert", "Side Dish", "Soup"]}
tags = {n: root.post("/api/organizers/tags", {"name": n}) for n in
        ["Quick", "Vegetarian", "Family Favorite", "Make Ahead", "Spicy"]}
tools = {n: root.post("/api/organizers/tools", {"name": n}) for n in
         ["Oven", "Stand Mixer", "Cast Iron Pan", "Blender"]}


def ing(qty, unit, food, note=""):
    return {"quantity": qty, "unit": units[unit] if unit else None, "food": foods[food] if food else None,
            "note": note, "disableAmount": False, "display": "", "referenceId": str(uuid.uuid4())}


def recipe(session, name, *, desc, servings, cats_=(), tags_=(), tools_=(), ingredients=(), steps=(),
           public=True, locked=False, nutrition=None, prep="10 minutes", cook="20 minutes", notes=()):
    slug = session.post("/api/recipes", {"name": name})
    patch = {"description": desc, "recipeServings": servings, "recipeYieldQuantity": servings,
             "recipeYield": f"{servings} servings", "prepTime": prep, "cookTime": cook,
             "totalTime": None, "recipeCategory": [cats[c] for c in cats_], "tags": [tags[t] for t in tags_],
             "tools": [tools[t] for t in tools_], "recipeIngredient": list(ingredients),
             "recipeInstructions": [{"title": "", "text": s, "ingredientReferences": []} for s in steps],
             "settings": {"public": public, "showNutrition": True, "showAssets": True, "landscapeView": False,
                          "disableComments": False, "disableAmount": False, "locked": locked},
             "notes": [{"title": t, "text": x} for t, x in notes]}
    if nutrition:
        patch["nutrition"] = nutrition
    return session.patch(f"/api/recipes/{slug}", patch)


r_pancakes = recipe(root, "Fluffy Pancakes", desc="Weekend breakfast pancakes.", servings=4,
                    cats_=["Breakfast"], tags_=["Quick", "Vegetarian", "Family Favorite"], tools_=["Stand Mixer"],
                    ingredients=[ing(250, "gram", "flour"), ing(2, "tablespoon", "sugar"), ing(1, "pinch", "salt"),
                                 ing(2, "piece", "egg"), ing(300, "milliliter", "milk"),
                                 ing(30, "gram", "butter", "melted")],
                    steps=["Whisk the dry ingredients.", "Add eggs, milk and butter; mix until smooth.",
                           "Cook ladlefuls on a hot pan until golden on both sides."],
                    nutrition={"calories": "220", "proteinContent": "7", "carbohydrateContent": "30"},
                    notes=[("Tip", "Rest the batter for 10 minutes.")])
r_tomato = recipe(root, "Tomato Basil Soup", desc="Simple soup from ripe tomatoes.", servings=4,
                  cats_=["Soup", "Dinner"], tags_=["Vegetarian", "Make Ahead"], tools_=["Blender"],
                  ingredients=[ing(1, "kilogram", "tomato"), ing(1, "piece", "onion"), ing(2, "piece", "garlic"),
                               ing(1, "tablespoon", "olive oil"), ing(10, "gram", "basil"), ing(None, None, None, "Salt to taste")],
                  steps=["Sweat onion and garlic in olive oil.", "Add tomatoes and simmer 20 minutes.",
                         "Blend with basil and season."], cook="30 minutes")
r_chicken = recipe(root, "Garlic Butter Chicken", desc="Pan-seared chicken with garlic butter.", servings=2,
                   cats_=["Dinner"], tags_=["Quick"], tools_=["Cast Iron Pan"],
                   ingredients=[ing(2, "piece", "chicken breast"), ing(40, "gram", "butter"),
                                ing(3, "piece", "garlic"), ing(1, "pinch", "salt")],
                   steps=["Season the chicken.", "Sear 6 minutes per side.", "Baste with garlic butter."])
r_bread = recipe(root, "Crusty Bread", desc="Overnight no-knead bread.", servings=8,
                 cats_=["Side Dish"], tags_=["Make Ahead"], tools_=["Oven"],
                 ingredients=[ing(500, "gram", "flour"), ing(10, "gram", "salt")],
                 steps=["Mix flour, salt and water; rest overnight.", "Bake at 230 C for 45 minutes."],
                 prep="15 minutes", cook="45 minutes", public=False)
r_spaghetti = recipe(alice, "Spaghetti Pomodoro", desc="North household weeknight pasta.", servings=3,
                     cats_=["Dinner"], tags_=["Quick", "Vegetarian"],
                     ingredients=[ing(300, "gram", "spaghetti"), ing(400, "gram", "tomato"),
                                  ing(2, "tablespoon", "olive oil"), ing(30, "gram", "parmesan")],
                     steps=["Boil pasta.", "Cook tomatoes with olive oil.", "Toss and top with parmesan."])
r_rice = recipe(alice, "Garlic Fried Rice", desc="Leftover rice, quick.", servings=2,
                cats_=["Side Dish"], tags_=["Quick", "Spicy"], tools_=["Cast Iron Pan"],
                ingredients=[ing(2, "cup", "rice"), ing(3, "piece", "garlic"), ing(1, "piece", "egg")],
                steps=["Fry garlic.", "Add rice and egg, stir-fry."], public=False)
r_cake = recipe(bob, "Butter Cake", desc="South household celebration cake.", servings=10,
                cats_=["Dessert"], tags_=["Family Favorite"], tools_=["Oven", "Stand Mixer"],
                ingredients=[ing(250, "gram", "butter"), ing(250, "gram", "sugar"), ing(4, "piece", "egg"),
                             ing(250, "gram", "flour")],
                steps=["Cream butter and sugar.", "Beat in eggs.", "Fold in flour; bake 50 minutes."],
                cook="50 minutes", locked=True)
r_toast = recipe(bob, "Tomato Toast", desc="Toasted bread with tomato and olive oil.", servings=1,
                 cats_=["Breakfast"], tags_=["Quick", "Vegetarian"],
                 ingredients=[ing(2, "piece", "bread"), ing(1, "piece", "tomato"), ing(1, "teaspoon", "olive oil")],
                 steps=["Toast the bread.", "Top with grated tomato and oil."], prep="5 minutes", cook="5 minutes")

# đánh giá, yêu thích, bình luận, dòng thời gian, chia sẻ
alice.post(f"/api/users/{u_alice['id']}/ratings/{r_pancakes['slug']}", {"rating": 5, "isFavorite": True})
bob.post(f"/api/users/{u_bob['id']}/ratings/{r_pancakes['slug']}", {"rating": 4, "isFavorite": False})
bob.post(f"/api/users/{u_bob['id']}/ratings/{r_tomato['slug']}", {"rating": 3, "isFavorite": True})
root.post(f"/api/users/{me['id']}/ratings/{r_cake['slug']}", {"rating": 5, "isFavorite": True})
alice.post("/api/comments", {"recipeId": r_pancakes["id"], "text": "Added blueberries, great result."})
bob.post("/api/comments", {"recipeId": r_pancakes["id"], "text": "Works with oat milk too."})
limited.post("/api/comments", {"recipeId": r_tomato["id"], "text": "Could use more basil."})
for sess, r, subj in [(root, r_pancakes, "Made for brunch"), (alice, r_spaghetti, "Weeknight dinner"),
                      (bob, r_cake, "Birthday")]:
    sess.post("/api/recipes/timeline/events", {"recipeId": r["id"], "subject": subj, "eventType": "info",
                                               "eventMessage": "", "timestamp": "2026-11-01T18:00:00Z"})
root.post("/api/shared/recipes", {"recipeId": r_tomato["id"], "expiresAt": "2027-12-31T00:00:00Z"})

# ---------------------------------------------------------------- dữ liệu cấp hộ
root.post("/api/households/cookbooks", {"name": "Weeknight Dinners", "description": "Quick dinners",
                                        "public": True, "position": 1,
                                        "queryFilterString": f'recipe_category.id IN ["{cats["Dinner"]["id"]}"]'})
root.post("/api/households/cookbooks", {"name": "Vegetarian", "description": "", "public": False, "position": 2,
                                        "queryFilterString": f'tags.id CONTAINS ALL ["{tags["Vegetarian"]["id"]}"]'})
alice.post("/api/households/cookbooks", {"name": "North Favorites", "description": "", "public": True,
                                         "position": 1, "queryFilterString": f'tags.id IN ["{tags["Quick"]["id"]}"]'})
bob.post("/api/households/cookbooks", {"name": "Sweet Things", "description": "", "public": False, "position": 1,
                                       "queryFilterString": f'recipe_category.id IN ["{cats["Dessert"]["id"]}"]'})

for sess, lname, items in [
    (root, "Weekly Groceries", [("milk", 1, "piece", False), ("egg", 12, "piece", False), ("flour", 1, "kilogram", True)]),
    (alice, "North Pantry", [("spaghetti", 500, "gram", False), ("parmesan", 100, "gram", False)]),
    (bob, "Party Supplies", [("butter", 500, "gram", False), ("sugar", 1, "kilogram", True)]),
]:
    sl = sess.post("/api/households/shopping/lists", {"name": lname})
    for pos, (food, qty, unit, checked) in enumerate(items):
        sess.post("/api/households/shopping/items", {
            "shoppingListId": sl["id"], "foodId": foods[food]["id"], "unitId": units[unit]["id"],
            "quantity": qty, "checked": checked, "position": pos, "note": "", "labelId": foods[food]["labelId"]})
    if sess is root:
        sess.post(f"/api/households/shopping/lists/{sl['id']}/recipe/{r_tomato['id']}", {"recipeIncrementQuantity": 1})
        sess.post("/api/households/shopping/items", {"shoppingListId": sl["id"], "note": "paper towels",
                                                     "quantity": 1, "isFood": False, "position": 9})

for sess, entries in [
    (root, [("2026-11-23", "dinner", r_chicken), ("2026-11-24", "breakfast", r_pancakes),
            ("2026-11-25", "dinner", r_tomato), ("2026-11-26", "side", None)]),
    (alice, [("2026-11-23", "dinner", r_spaghetti), ("2026-11-24", "lunch", r_rice)]),
    (bob, [("2026-11-28", "side", r_cake)]),
]:
    for date, et, r in entries:
        body = {"date": date, "entryType": et, "title": "" if r else "Leftovers", "text": "" if r else "Use up the fridge"}
        if r:
            body["recipeId"] = r["id"]
        sess.post("/api/households/mealplans", body)
root.post("/api/households/mealplans/rules", {"day": "friday", "entryType": "dinner",
                                             "queryFilterString": f'tags.id IN ["{tags["Quick"]["id"]}"]'})
root.post("/api/households/mealplans/rules", {"day": "unset", "entryType": "breakfast",
                                             "queryFilterString": f'recipe_category.id IN ["{cats["Breakfast"]["id"]}"]'})
alice.post("/api/households/mealplans/rules", {"day": "monday", "entryType": "dinner", "queryFilterString": ""})

root.post("/api/households/webhooks", {"enabled": False, "name": "Daily plan export",
                                      "url": "http://hooks.invalid/mealie", "webhookType": "mealplan",
                                      "scheduledTime": "07:00"})
bob.post("/api/households/webhooks", {"enabled": False, "name": "South plan", "url": "http://hooks.invalid/south",
                                     "webhookType": "mealplan", "scheduledTime": "18:30"})
root.post("/api/households/events/notifications", {"name": "Household feed", "appriseUrl": "json://hooks.invalid/feed"})
root.post("/api/households/recipe-actions", {"actionType": "link", "title": "Search video",
                                            "url": "https://video.invalid/search?q=${slug}"})
alice.post("/api/households/recipe-actions", {"actionType": "post", "title": "Send to display",
                                             "url": "http://display.invalid/recipe"})
root.put("/api/households/preferences", {"privateHousehold": False, "lockRecipeEditsFromOtherHouseholds": True,
                                         "firstDayOfWeek": 1, "recipePublic": True, "recipeShowNutrition": True,
                                         "recipeShowAssets": True, "recipeLandscapeView": False,
                                         "recipeDisableComments": False, "recipeDisableAmount": False})
bob.put("/api/households/preferences", {"privateHousehold": True, "lockRecipeEditsFromOtherHouseholds": True,
                                        "firstDayOfWeek": 0, "recipePublic": False, "recipeShowNutrition": False,
                                        "recipeShowAssets": False, "recipeLandscapeView": False,
                                        "recipeDisableComments": False, "recipeDisableAmount": False})

# ---------------------------------------------------------------- nhóm Neighbors (dữ liệu tách biệt)
nlabel = nina.post("/api/groups/labels", {"name": "Garden", "color": "#8BC34A"})
nfood = nina.post("/api/foods", {"name": "zucchini", "pluralName": "zucchinis", "labelId": nlabel["id"]})
ntag = nina.post("/api/organizers/tags", {"name": "Garden Harvest"})
nslug = nina.post("/api/recipes", {"name": "Zucchini Fritters"})
nina.patch(f"/api/recipes/{nslug}", {"description": "From the garden.", "recipeServings": 4, "tags": [ntag],
                                     "recipeIngredient": [{"quantity": 2, "food": nfood, "note": "grated",
                                                           "disableAmount": False, "display": "",
                                                           "referenceId": str(uuid.uuid4())}],
                                     "recipeInstructions": [{"title": "", "text": "Grate, squeeze, fry.",
                                                             "ingredientReferences": []}]})
nl = nina.post("/api/households/shopping/lists", {"name": "Neighbors List"})
nina.post("/api/households/shopping/items", {"shoppingListId": nl["id"], "foodId": nfood["id"], "quantity": 3,
                                             "position": 0, "note": ""})
nina.post("/api/households/cookbooks", {"name": "Garden", "description": "", "public": True, "position": 1,
                                        "queryFilterString": f'tags.id IN ["{ntag["id"]}"]'})

# --- tiền đề lỗi (Codex) ---

# ---------------------------------------------------------------- API token dài hạn (cuối cùng)
tokens = {}
for name, sess in [("admin", root), ("alice", alice), ("bob", bob), ("limited", limited)]:
    tokens[name] = sess.post("/api/users/api-tokens", {"name": "bench", "integrationId": "generic"})["token"]
print("TOKENS " + json.dumps(tokens))
