"""Tài khoản bổ sung cho case Dolibarr (chạy sau mỗi lần reset; dữ liệu reset thì tạo lại).

- alice, bob (vai trò `sales`): đọc/tạo bên thứ ba, đơn hàng, báo giá, nhưng **không** có quyền "xem mọi khách
  hàng" (societe/client/voir), nên theo thiết kế của Dolibarr mỗi người chỉ thấy bên thứ ba được gán cho mình.
  Hai tài khoản cùng vai trò, khác chủ sở hữu: dùng làm peers cho kiểm BOLA.
- viewer (vai trò `viewer`): chỉ đọc (sản phẩm, danh mục, mọi bên thứ ba), không ghi. Bỏ qua nếu fixture đã có (case 26066).

Ghi thẳng vào DB vì REST API của Dolibarr không có endpoint cấp quyền. Không dùng thông tin riêng của case.
"""
import os
import subprocess

# Quyền chỉ được cấp nếu module tương ứng đang bật trong fixture (dòng có trong llx_rights_def).
SALES = [("societe", "lire", None), ("societe", "creer", None), ("societe", "contact", "lire"),
         ("societe", "contact", "creer"), ("commande", "lire", None), ("commande", "creer", None),
         ("propal", "lire", None), ("propal", "creer", None), ("produit", "lire", None)]
USERS = [
    # login, api key, vai trò, danh sách (module, perms, subperms)
    ("alice", "BenchAliceKey00000000000000000003", "sales",
     SALES),
    ("bob", "BenchBobKey000000000000000000004", "sales",
     SALES),
    ("viewer", "BenchViewerKey000000000000000002", "viewer",
     [("produit", "lire", None), ("categorie", "lire", None), ("societe", "lire", None), ("societe", "client", "voir")]),
]


def mysql(sql):
    cmd = ["docker", "compose", "-p", os.environ["BENCH_PROJECT"], "-f",
           os.path.join(os.environ["BENCH_CASE_DIR"], "env", "compose.yml"), "exec", "-T", "db",
           "mysql", "-uroot", "-prootpassword", "-N", "dolibarr", "-e", sql]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"mysql lỗi: {r.stderr.strip()[:300]}\nSQL: {sql[:300]}")
    return r.stdout.strip()


def main():
    for login, key, role, rights in USERS:
        if mysql(f"SELECT COUNT(*) FROM llx_user WHERE login='{login}'") != "0":
            print(f"{login}: đã có, bỏ qua")
            continue
        mysql("INSERT INTO llx_user (entity, login, lastname, firstname, email, admin, statut, api_key, pass_crypted, datec) "
              f"VALUES (1, '{login}', '{login.capitalize()}', 'Bench', '{login}@example.com', 0, 1, '{key}', "
              f"'$2y$10$benchbenchbenchbenchbeOrnZy0n8m5yN6c1x7W9yQ7c5x1Y2a', NOW())")
        uid = mysql(f"SELECT rowid FROM llx_user WHERE login='{login}'")
        n = 0
        for module, perms, sub in rights:
            cond = f"module='{module}' AND perms='{perms}' AND " + (f"subperms='{sub}'" if sub else "(subperms IS NULL OR subperms='')")
            rid = mysql(f"SELECT id FROM llx_rights_def WHERE {cond} AND entity=1 LIMIT 1")
            if rid:
                mysql(f"INSERT INTO llx_user_rights (entity, fk_user, fk_id) VALUES (1, {uid}, {rid})")
                n += 1
        print(f"{login} ({role}): id {uid}, {n}/{len(rights)} quyền")


if __name__ == "__main__":
    main()
