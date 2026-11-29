"""Dữ liệu nền cho case superset-multi-eval, theo mô hình dữ liệu Superset (không theo lỗi).

Chạy bên trong container sut trên DB trống đã `superset db upgrade` + `superset init`:
    python - < fixture_build.py        (tools/build_superset_multi_fixture.sh gọi)
In ra `TOKENS {...}` (JWT dài hạn của từng tài khoản) ở dòng cuối.

Ba phần:
1. Bảng dữ liệu nguồn trong DB `examples` (psycopg2 thẳng).
2. Người dùng và vai trò (app context, security_manager).
3. Đối tượng Superset tạo qua REST API của chính service (database, dataset, chart, dashboard, saved query,
   annotation, CSS template, tag, report, RLS, favorite, lịch sử SQL Lab), mỗi request in một dòng `METHOD path status`.
"""
import json
import sys
import urllib.error
import urllib.request

import psycopg2

BASE = "http://localhost:8088"
PASSWORDS = {
    "admin": "Admin#Pass12345",
    "alice": "Alice#Pass12345",
    "bob": "Bob#Pass1234567",
    "gina": "Gina#Pass123456",
    "nora": "Nora#Pass123456",
}

# ---------------------------------------------------------------- 1. dữ liệu nguồn

EXAMPLES_SQL = r"""
DROP SCHEMA IF EXISTS sales CASCADE;
DROP SCHEMA IF EXISTS ops CASCADE;
CREATE SCHEMA sales;
CREATE SCHEMA ops;
CREATE TABLE sales.customers (
  customer_id integer PRIMARY KEY, name text NOT NULL, segment text, country text, region text, signup_date date);
CREATE TABLE sales.products (
  product_id integer PRIMARY KEY, sku text UNIQUE, product_name text, category text, unit_price numeric(10,2));
CREATE TABLE sales.orders (
  order_id integer PRIMARY KEY, order_ts timestamp NOT NULL, customer_id integer REFERENCES sales.customers,
  product_id integer REFERENCES sales.products, quantity integer, discount numeric(4,2), channel text, status text);
CREATE TABLE ops.web_events (
  event_id bigint PRIMARY KEY, event_ts timestamp, session_id text, page text, country text, device text,
  duration_ms integer, is_bounce boolean);
CREATE TABLE ops.tickets (
  ticket_id integer PRIMARY KEY, opened_at timestamp, closed_at timestamp, priority text, team text,
  satisfaction smallint, region text);

INSERT INTO sales.customers
SELECT i, 'Customer ' || lpad(i::text, 3, '0'),
       (ARRAY['Consumer','Corporate','Home Office','Public Sector'])[1 + i % 4],
       (ARRAY['Vietnam','Japan','Germany','Brazil','Canada','Kenya','France','India'])[1 + i % 8],
       (ARRAY['APAC','APAC','EMEA','LATAM','NA','EMEA','EMEA','APAC'])[1 + i % 8],
       date '2022-01-01' + (i * 7)
FROM generate_series(1, 120) i;

INSERT INTO sales.products
SELECT i, 'SKU-' || lpad(i::text, 4, '0'),
       (ARRAY['Desk','Chair','Lamp','Monitor','Keyboard','Mouse','Notebook','Pen','Backpack','Bottle'])[1 + i % 10] || ' ' || i,
       (ARRAY['Furniture','Furniture','Office','Technology','Technology','Technology','Office','Office','Accessories','Accessories'])[1 + i % 10],
       round((5 + (i * 37) % 400)::numeric + 0.99, 2)
FROM generate_series(1, 40) i;

INSERT INTO sales.orders
SELECT i, timestamp '2024-01-01' + (i * interval '83 minutes'),
       1 + (i * 13) % 120, 1 + (i * 7) % 40, 1 + i % 9,
       (ARRAY[0, 0, 0.05, 0.1, 0.2])[1 + i % 5],
       (ARRAY['web','store','partner'])[1 + i % 3],
       (ARRAY['completed','completed','completed','returned','cancelled'])[1 + i % 5]
FROM generate_series(1, 6000) i;

INSERT INTO ops.web_events
SELECT i, timestamp '2024-06-01' + (i * interval '7 minutes'), 's' || (i / 5),
       (ARRAY['/','/pricing','/docs','/blog','/signup','/login'])[1 + i % 6],
       (ARRAY['Vietnam','Japan','Germany','Brazil','Canada','Kenya','France','India'])[1 + i % 8],
       (ARRAY['desktop','mobile','tablet'])[1 + i % 3], 200 + (i * 53) % 9000, i % 4 = 0
FROM generate_series(1, 4000) i;

INSERT INTO ops.tickets
SELECT i, timestamp '2024-03-01' + (i * interval '5 hours'),
       CASE WHEN i % 6 = 0 THEN NULL ELSE timestamp '2024-03-01' + (i * interval '5 hours') + ((1 + i % 40) * interval '1 hour') END,
       (ARRAY['low','medium','high','urgent'])[1 + i % 4], (ARRAY['billing','platform','onboarding'])[1 + i % 3],
       CASE WHEN i % 6 = 0 THEN NULL ELSE 1 + i % 5 END,
       (ARRAY['APAC','EMEA','LATAM','NA'])[1 + i % 4]
FROM generate_series(1, 900) i;
"""

conn = psycopg2.connect(host="db", dbname="examples", user="superset", password="superset")
conn.autocommit = True
with conn.cursor() as cur:
    cur.execute(EXAMPLES_SQL)
conn.close()
print("examples: sales.customers, sales.products, sales.orders, ops.web_events, ops.tickets")

# ---------------------------------------------------------------- 2. người dùng và vai trò

from superset.app import create_app  # noqa: E402

app = create_app()
with app.app_context():
    from superset import db, security_manager as sm

    def user(username, first, last, roles):
        u = sm.find_user(username=username)
        if not u:
            u = sm.add_user(username, first, last, f"{username}@example.test",
                            [sm.find_role(r) for r in roles], password=PASSWORDS[username])
        return u

    for name in ("Sales Reader", "Ops Reader"):
        if not sm.find_role(name):
            sm.add_role(name)
    db.session.commit()
    user("alice", "Alice", "Nguyen", ["Alpha", "sql_lab"])
    user("bob", "Bob", "Tran", ["Alpha", "sql_lab"])
    user("gina", "Gina", "Le", ["Gamma", "Sales Reader"])
    user("nora", "Nora", "Pham", ["Gamma", "Ops Reader"])
    db.session.commit()
    print("users:", [u.username for u in db.session.query(sm.user_model).all()])

# ---------------------------------------------------------------- 3. đối tượng qua REST


def call(method, path, token=None, body=None, ok=(200, 201)):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    print(f"{method} {path} {status}")
    out = json.loads(raw) if raw else None
    if status not in ok:
        print(raw[:2000].decode(errors="replace"))
        sys.exit(1)
    return out


def login(username):
    return call("POST", "/api/v1/security/login", body={
        "username": username, "password": PASSWORDS[username], "provider": "db", "refresh": False})["access_token"]


TOK = {u: login(u) for u in ("admin", "alice", "bob", "gina")}
A = TOK["admin"]
UID = {}
for u in ("admin", "alice", "bob", "gina", "nora"):
    with app.app_context():
        from superset import security_manager as sm
        UID[u] = sm.find_user(username=u).id

# Kết nối dữ liệu
warehouse = call("POST", "/api/v1/database/", A, {
    "database_name": "Warehouse", "sqlalchemy_uri": "postgresql+psycopg2://superset:superset@db:5432/examples",
    "expose_in_sqllab": True, "allow_ctas": False, "allow_cvas": False, "allow_dml": False,
    "allow_run_async": False, "allow_file_upload": False,
    "extra": json.dumps({"metadata_params": {}, "engine_params": {}, "schemas_allowed_for_file_upload": []})})["id"]
ops_db = call("POST", "/api/v1/database/", A, {
    "database_name": "Operations", "sqlalchemy_uri": "postgresql+psycopg2://superset:superset@db:5432/examples",
    "expose_in_sqllab": True, "allow_dml": False, "allow_run_async": False, "cache_timeout": 600})["id"]


def dataset(token, database, schema, table, owners, sql=None):
    body = {"database": database, "schema": schema, "table_name": table, "owners": owners}
    if sql:
        body["sql"] = sql
    return call("POST", "/api/v1/dataset/", token, body)["id"]


def with_metrics(ds, token, new):
    cur = call("GET", f"/api/v1/dataset/{ds}", token)["result"]
    have = {m["metric_name"]: m["id"] for m in cur.get("metrics", [])}
    out = [{"id": have[m["metric_name"]], **m} if m["metric_name"] in have else m for m in new]
    return out + [{"id": i, "metric_name": n} for n, i in have.items() if n not in {m["metric_name"] for m in new}]


ds_orders = dataset(A, warehouse, "sales", "orders", [UID["admin"], UID["alice"]])
ds_customers = dataset(A, warehouse, "sales", "customers", [UID["admin"]])
ds_products = dataset(TOK["alice"], warehouse, "sales", "products", [UID["alice"]])
ds_revenue = dataset(TOK["alice"], warehouse, "sales", "order_revenue", [UID["alice"]], sql=(
    "SELECT o.order_id, o.order_ts, c.region, c.segment, c.country, p.category, o.channel, o.status, o.quantity,\n"
    "       o.quantity * p.unit_price * (1 - o.discount) AS revenue\n"
    "FROM sales.orders o JOIN sales.customers c USING (customer_id) JOIN sales.products p USING (product_id)"))
ds_events = dataset(TOK["bob"], ops_db, "ops", "web_events", [UID["bob"]])
ds_tickets = dataset(TOK["bob"], ops_db, "ops", "tickets", [UID["bob"], UID["admin"]])

# Metric và cột tính toán cho dataset ảo, mô tả và dấu thời gian chính
rev = call("GET", f"/api/v1/dataset/{ds_revenue}", A)["result"]
cols = [{k: c.get(k) for k in ("id", "column_name", "type", "is_dttm", "groupby", "filterable", "verbose_name")}
        for c in rev["columns"]]
call("PUT", f"/api/v1/dataset/{ds_revenue}", TOK["alice"], {
    "description": "Order lines joined with customers and products; revenue after discount.",
    "main_dttm_col": "order_ts", "cache_timeout": 300,
    "columns": cols + [{"column_name": "order_month", "expression": "date_trunc('month', order_ts)",
                        "type": "TIMESTAMP", "is_dttm": True, "groupby": True, "filterable": True}],
    "metrics": with_metrics(ds_revenue, A, [
        {"metric_name": "count", "expression": "COUNT(*)", "verbose_name": "Orders"},
        {"metric_name": "total_revenue", "expression": "SUM(revenue)", "verbose_name": "Revenue", "d3format": ",.2f"},
        {"metric_name": "avg_quantity", "expression": "AVG(quantity)"}])})
call("PUT", f"/api/v1/dataset/{ds_tickets}", TOK["bob"], {
    "description": "Support tickets by team and priority.", "main_dttm_col": "opened_at",
    "metrics": with_metrics(ds_tickets, A, [{"metric_name": "count", "expression": "COUNT(*)"},
                                            {"metric_name": "avg_satisfaction", "expression": "AVG(satisfaction)"}])})
call("PUT", f"/api/v1/dataset/{ds_events}", TOK["bob"], {"main_dttm_col": "event_ts", "extra": json.dumps({"certification": {"certified_by": "Data team", "details": "Reviewed"}})})


def chart(token, name, viz, ds, params, owners, desc=None, cache=None):
    p = {"datasource": f"{ds}__table", "viz_type": viz, **params}
    cols = (params.get("groupby") or []) + ([params["x_axis"]] if params.get("x_axis") else []) + \
        (params.get("all_columns") or [])
    mets = params.get("metrics") or ([params["metric"]] if params.get("metric") else [])
    qc = {"datasource": {"id": ds, "type": "table"}, "force": False, "form_data": p,
          "queries": [{"columns": cols, "metrics": mets, "filters": [], "orderby": [],
                       "row_limit": params.get("row_limit", 1000), "time_range": "No filter",
                       "extras": {"having": "", "where": ""}}],
          "result_format": "json", "result_type": "full"}
    body = {"slice_name": name, "viz_type": viz, "datasource_id": ds, "datasource_type": "table",
            "params": json.dumps(p), "owners": owners, "query_context": json.dumps(qc),
            "query_context_generation": True}
    if desc:
        body["description"] = desc
    if cache:
        body["cache_timeout"] = cache
    return call("POST", "/api/v1/chart/", token, body)["id"]


SUM_REV = {"expressionType": "SQL", "sqlExpression": "SUM(revenue)", "label": "Revenue"}
c_rev_region = chart(TOK["alice"], "Revenue by region", "echarts_timeseries_bar", ds_revenue, {
    "x_axis": "region", "metrics": ["total_revenue"], "groupby": [], "time_range": "No filter", "row_limit": 1000},
    [UID["alice"]], "Total revenue per customer region.")
c_rev_month = chart(TOK["alice"], "Monthly revenue", "echarts_timeseries_line", ds_revenue, {
    "x_axis": "order_ts", "time_grain_sqla": "P1M", "metrics": ["total_revenue"], "groupby": ["channel"],
    "time_range": "No filter", "row_limit": 10000}, [UID["alice"]])
c_orders_total = chart(TOK["alice"], "Orders (total)", "big_number_total", ds_revenue, {
    "metric": "count", "time_range": "No filter"}, [UID["alice"], UID["bob"]])
c_segments = chart(A, "Revenue share by segment", "pie", ds_revenue, {
    "groupby": ["segment"], "metric": SUM_REV, "time_range": "No filter", "row_limit": 100}, [UID["admin"]])
c_top_customers = chart(A, "Top customers", "table", ds_customers, {
    "query_mode": "raw", "all_columns": ["customer_id", "name", "segment", "country"], "row_limit": 50,
    "time_range": "No filter", "order_by_cols": [], "adhoc_filters": []}, [UID["admin"]])
c_products = chart(TOK["alice"], "Product catalogue", "table", ds_products, {
    "query_mode": "aggregate", "groupby": ["category"], "metrics": ["count"], "time_range": "No filter",
    "row_limit": 100}, [UID["alice"]])
c_tickets_team = chart(TOK["bob"], "Tickets by team", "echarts_timeseries_bar", ds_tickets, {
    "x_axis": "team", "metrics": ["count"], "groupby": ["priority"], "time_range": "No filter", "row_limit": 100},
    [UID["bob"]])
c_csat = chart(TOK["bob"], "Average satisfaction", "big_number_total", ds_tickets, {
    "metric": "avg_satisfaction", "time_range": "No filter"}, [UID["bob"]], cache=120)
c_bounce = chart(TOK["bob"], "Bounce rate by device", "pie", ds_events, {
    "groupby": ["device"], "metric": {"expressionType": "SQL", "sqlExpression": "AVG(CASE WHEN is_bounce THEN 1 ELSE 0 END)",
                                      "label": "Bounce rate"}, "time_range": "No filter"}, [UID["bob"]])
c_orphan = chart(A, "Order status (draft)", "table", ds_orders, {
    "query_mode": "aggregate", "groupby": ["status"], "metrics": ["count"], "time_range": "No filter"}, [UID["admin"]])


def layout(chart_ids):
    pos = {"DASHBOARD_VERSION_KEY": "v2",
           "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
           "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]}}
    for n, cid in enumerate(chart_ids):
        row = f"ROW-{n}"
        pos["GRID_ID"]["children"].append(row)
        pos[row] = {"type": "ROW", "id": row, "children": [f"CHART-{cid}"], "parents": ["ROOT_ID", "GRID_ID"],
                    "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        pos[f"CHART-{cid}"] = {"type": "CHART", "id": f"CHART-{cid}", "children": [],
                               "parents": ["ROOT_ID", "GRID_ID", row],
                               "meta": {"chartId": cid, "width": 6, "height": 50}}
    return json.dumps(pos)


def dashboard(token, title, slug, charts, owners, published, roles=(), css=None):
    body = {"dashboard_title": title, "slug": slug, "owners": owners, "published": published,
            "position_json": layout(charts), "roles": list(roles),
            "json_metadata": json.dumps({"color_scheme": "supersetColors", "refresh_frequency": 0,
                                         "native_filter_configuration": [], "cross_filters_enabled": True})}
    if css:
        body["css"] = css
    did = call("POST", "/api/v1/dashboard/", token, body)["id"]
    return did


with app.app_context():
    from superset import security_manager as sm
    ROLE = {r: sm.find_role(r).id for r in ("Sales Reader", "Ops Reader", "Gamma", "Alpha")}

d_sales = dashboard(TOK["alice"], "Sales overview", "sales-overview",
                    [c_rev_region, c_rev_month, c_orders_total, c_segments], [UID["alice"]], True,
                    roles=[ROLE["Sales Reader"]])
d_ops = dashboard(TOK["bob"], "Support operations", "support-ops", [c_tickets_team, c_csat], [UID["bob"]], True,
                  roles=[ROLE["Ops Reader"]])
d_web = dashboard(TOK["bob"], "Web traffic", None, [c_bounce], [UID["bob"], UID["alice"]], False)
d_exec = dashboard(A, "Executive summary", "exec-summary", [c_orders_total, c_top_customers, c_csat],
                   [UID["admin"]], True, css=".dashboard-header { background: #f7f7f7; }")
d_draft = dashboard(TOK["alice"], "Product review (draft)", None, [c_products], [UID["alice"]], False)
# Chart gắn vào dashboard qua quan hệ dashboards (ngoài position_json) để danh sách chart/dashboard khớp nhau
for cid, dids in ((c_rev_region, [d_sales]), (c_rev_month, [d_sales]), (c_orders_total, [d_sales, d_exec]),
                  (c_segments, [d_sales]), (c_tickets_team, [d_ops]), (c_csat, [d_ops, d_exec]),
                  (c_bounce, [d_web]), (c_top_customers, [d_exec]), (c_products, [d_draft])):
    owner_tok = {c_rev_region: "alice", c_rev_month: "alice", c_orders_total: "alice", c_products: "alice",
                 c_tickets_team: "bob", c_csat: "bob", c_bounce: "bob"}.get(cid, "admin")
    call("PUT", f"/api/v1/chart/{cid}", TOK[owner_tok], {"dashboards": dids})

# Saved query, lịch sử SQL Lab
for tok, label, dbid, schema, sql in (
        ("alice", "Revenue by channel", warehouse, "sales",
         "SELECT channel, SUM(quantity) AS units FROM sales.orders GROUP BY channel ORDER BY units DESC"),
        ("alice", "Customers per country", warehouse, "sales",
         "SELECT country, COUNT(*) FROM sales.customers GROUP BY country"),
        ("bob", "Open urgent tickets", ops_db, "ops",
         "SELECT * FROM ops.tickets WHERE closed_at IS NULL AND priority = 'urgent' LIMIT 100")):
    call("POST", "/api/v1/saved_query/", TOK[tok], {"label": label, "db_id": dbid, "schema": schema, "sql": sql,
                                                    "description": f"Saved by {tok}."})
for tok, dbid, sql in (("alice", warehouse, "SELECT COUNT(*) FROM sales.orders"),
                       ("bob", ops_db, "SELECT team, COUNT(*) FROM ops.tickets GROUP BY team")):
    call("POST", "/api/v1/sqllab/execute/", TOK[tok], {"database_id": dbid, "sql": sql, "schema": "public",
                                                       "runAsync": False, "client_id": f"fx{tok[:3]}{dbid}x",
                                                       "queryLimit": 100}, ok=(200, 202))

# Annotation layer, CSS template
layer = call("POST", "/api/v1/annotation_layer/", A, {"name": "Business events", "descr": "Launches and incidents"})["id"]
for short, start, end in (("Spring campaign", "2024-03-01 00:00:00", "2024-03-31 00:00:00"),
                          ("Checkout outage", "2024-07-12 08:00:00", "2024-07-12 11:30:00")):
    call("POST", f"/api/v1/annotation_layer/{layer}/annotation/", A, {
        "short_descr": short, "start_dttm": start, "end_dttm": end, "long_descr": f"{short} (seed)"})
call("POST", "/api/v1/annotation_layer/", A, {"name": "Holidays", "descr": "Public holidays"})
call("POST", "/api/v1/css_template/", A, {"template_name": "Compact", "css": ".chart-header { font-size: 12px; }"})
call("POST", "/api/v1/css_template/", TOK["alice"], {"template_name": "Brand colors",
                                                      "css": ".dashboard { --brand: #1a73e8; }"})

# Tag và favorite
call("POST", "/api/v1/tag/", A, {"name": "finance", "description": "Finance team assets",
                                 "objects_to_tag": [["dashboard", d_sales], ["chart", c_rev_region]]})
call("POST", "/api/v1/tag/", A, {"name": "support", "description": "", "objects_to_tag": [["dashboard", d_ops]]})
call("POST", f"/api/v1/dashboard/{d_exec}/favorites/", TOK["bob"])
call("POST", f"/api/v1/dashboard/{d_web}/favorites/", TOK["alice"])
call("POST", f"/api/v1/chart/{c_rev_month}/favorites/", TOK["alice"])

# Báo cáo định kỳ (không có worker chạy lịch: chỉ lưu cấu hình)
call("POST", "/api/v1/report/", TOK["alice"], {
    "type": "Report", "name": "Weekly sales digest", "crontab": "0 8 * * 1", "timezone": "UTC",
    "dashboard": d_sales, "owners": [UID["alice"]], "active": True, "creation_method": "alerts_reports",
    "report_format": "PDF", "working_timeout": 3600, "log_retention": 90,
    "recipients": [{"type": "Email", "recipient_config_json": {"target": "sales-team@example.test"}}]})
call("POST", "/api/v1/report/", TOK["bob"], {
    "type": "Alert", "name": "Urgent backlog", "crontab": "*/30 * * * *", "timezone": "UTC",
    "chart": c_csat, "database": ops_db, "sql": "SELECT COUNT(*) FROM ops.tickets WHERE closed_at IS NULL",
    "validator_type": "operator", "validator_config_json": {"op": ">", "threshold": 100},
    "owners": [UID["bob"]], "active": False, "creation_method": "alerts_reports", "grace_period": 3600,
    "recipients": [{"type": "Email", "recipient_config_json": {"target": "support-leads@example.test"}}]})

# Row level security: Sales Reader chỉ thấy khu vực APAC trên dataset doanh thu
call("POST", "/api/v1/rowlevelsecurity/", A, {
    "name": "APAC only", "filter_type": "Regular", "tables": [ds_revenue, ds_customers],
    "roles": [ROLE["Sales Reader"]], "clause": "region = 'APAC'", "group_key": "region",
    "description": "Regional analysts see their own region."})

# Quyền đọc dữ liệu của hai vai trò đọc
with app.app_context():
    from superset import db, security_manager as sm
    from superset.connectors.sqla.models import SqlaTable

    def grant(role_name, ds_ids):
        role = sm.find_role(role_name)
        for t in db.session.query(SqlaTable).filter(SqlaTable.id.in_(ds_ids)).all():
            pv = sm.find_permission_view_menu("datasource_access", t.perm)
            if pv and pv not in role.permissions:
                role.permissions.append(pv)
        db.session.commit()

    grant("Sales Reader", [ds_revenue, ds_customers, ds_products])
    grant("Ops Reader", [ds_tickets, ds_events])

# --- tiền đề lỗi (người chọn lỗi bổ sung ở đây) ---

TOKENS = {u: login(u) for u in ("admin", "alice", "bob", "gina")}
print("TOKENS " + json.dumps(TOKENS))
