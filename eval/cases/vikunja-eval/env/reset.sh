#!/bin/bash
# Đưa Vikunja về fixture: dừng app, tạo lại DB từ template, khởi động lại (app không giữ kết nối cũ).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U vikunja -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS vikunja WITH (FORCE);" -c "CREATE DATABASE vikunja TEMPLATE vikunja_fixture OWNER vikunja;"
dc start sut >/dev/null 2>&1
