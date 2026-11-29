# Cấu hình Superset cho case superset-multi-eval (mount vào /app/pythonpath, image chính thức đọc qua PYTHONPATH).
# Chỉ chỉnh những gì cần để dùng làm môi trường kiểm thử API: DB Postgres, khóa ký cố định, token API dài hạn,
# tắt CSRF cho API gọi bằng Bearer token, tắt giới hạn tốc độ đăng nhập. Cờ tính năng ghi ở FEATURE_FLAGS.
from datetime import timedelta
from pathlib import Path

SECRET_KEY = Path("/app/bench/secret").read_text().strip()
SQLALCHEMY_DATABASE_URI = "postgresql+psycopg2://superset:superset@db:5432/superset"
SQLALCHEMY_EXAMPLES_URI = "postgresql+psycopg2://superset:superset@db:5432/examples"

# Token API (JWT) dài hạn để token ghi trong case còn hiệu lực; khóa ký cố định ở env/secret.
JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=3650)
JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=3650)

WTF_CSRF_ENABLED = False
AUTH_RATE_LIMITED = False
RATELIMIT_ENABLED = False
TALISMAN_ENABLED = False
FAB_API_SWAGGER_UI = True
# API quản lý người dùng, vai trò, quyền của Flask-AppBuilder (/api/v1/security/...), chỉ admin dùng được.
FAB_ADD_SECURITY_API = True

FEATURE_FLAGS = {
    "TAGGING_SYSTEM": True,
    "DASHBOARD_RBAC": True,
    "ALERT_REPORTS": True,
}

CACHE_CONFIG = {"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 300}
DATA_CACHE_CONFIG = CACHE_CONFIG
