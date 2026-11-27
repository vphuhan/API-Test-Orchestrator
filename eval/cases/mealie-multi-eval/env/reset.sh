#!/bin/bash
# Đưa Mealie về đúng fixture: xóa file người dùng tải lên trong /app/data (giữ khóa ký), thay DB mealie bằng
# bản sao template, khởi động lại app (xóa trạng thái trong bộ nhớ).
# BENCH_RESET=warm (reset nóng, design-notes/14): xóa file và tạo lại DB nhưng không dừng/khởi động app; xóa file
# lỗi thì reset thất bại (mã thoát khác 0). Mặc định (BENCH_RESET trống hoặc full): như cũ.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
CLEAN='cd /app/data && for d in recipes users backups .temp groups households; do if [ -d "$d" ]; then find "$d" -mindepth 1 -delete || exit 1; fi; done; true'
recreate_db() {
  dc exec -T db psql -U mealie -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS mealie WITH (FORCE);" -c "CREATE DATABASE mealie TEMPLATE mealie_fixture OWNER mealie;"
}
if [ "${BENCH_RESET:-full}" = "warm" ]; then
  dc exec -T sut sh -c "$CLEAN" >/dev/null
  recreate_db
  exit 0
fi
dc exec -T sut sh -c "$CLEAN" >/dev/null 2>&1 || true
dc stop sut >/dev/null 2>&1
recreate_db
dc start sut >/dev/null 2>&1
