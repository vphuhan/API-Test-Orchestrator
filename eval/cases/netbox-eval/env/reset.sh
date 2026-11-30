#!/bin/bash
# Đưa NetBox về fixture: tạo lại DB netbox từ template, xóa cache redis. BENCH_RESET=warm: không dừng app (kết nối DB
# cũ bị ngắt, Django mở lại); mặc định: dừng app, tạo lại DB, khởi động lại.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
recreate() {
  dc exec -T db psql -U netbox -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS netbox WITH (FORCE);" -c "CREATE DATABASE netbox TEMPLATE netbox_fixture OWNER netbox;"
  dc exec -T redis redis-cli FLUSHALL >/dev/null
}
if [ "${BENCH_RESET:-full}" = "warm" ]; then recreate; exit 0; fi
dc stop sut >/dev/null 2>&1
recreate
dc start sut >/dev/null 2>&1
