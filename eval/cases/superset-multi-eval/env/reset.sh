#!/bin/bash
# Đưa Superset về đúng fixture: dừng app, thay DB superset (metadata) và examples (dữ liệu nguồn) bằng bản sao
# template, khởi động lại app (xóa cache trong bộ nhớ của từng worker).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc stop sut >/dev/null 2>&1
for d in superset examples; do
  dc exec -T db psql -U superset -d postgres -qc "DROP DATABASE IF EXISTS $d WITH (FORCE);" -c "CREATE DATABASE $d TEMPLATE ${d}_fixture OWNER superset;"
done
dc start sut >/dev/null 2>&1
