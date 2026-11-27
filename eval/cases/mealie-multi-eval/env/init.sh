#!/bin/bash
# Chạy một lần sau compose up: nạp fixture vào DB mealie_fixture để reset nhanh bằng template.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
# Image postgres chạy một server tạm khi khởi tạo rồi tắt: chờ sẵn sàng 2 lần liên tiếp cách nhau 3 giây.
ok=0; for i in $(seq 1 60); do
  if dc exec -T db psql -U mealie -d postgres -qtAc "select 1" >/dev/null 2>&1; then ok=$((ok+1)); [ $ok -ge 2 ] && break; else ok=0; fi; sleep 3
done
dc exec -T db psql -U mealie -d postgres -qc "DROP DATABASE IF EXISTS mealie_fixture WITH (FORCE);" -c "CREATE DATABASE mealie_fixture OWNER mealie;"
gunzip -c "$BENCH_CASE_DIR/env/fixture.sql.gz" | dc exec -T db psql -U mealie -d mealie_fixture -q -v ON_ERROR_STOP=1 >/dev/null
echo "fixture loaded"
