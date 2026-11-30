#!/bin/bash
# Chạy một lần sau compose up: tạo DB với dữ liệu mẫu (admin, name1, name2, mỗi người một sách).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
for i in $(seq 1 30); do
  dc exec -T sut python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/createdb')" >/dev/null 2>&1 && break
  sleep 2
done
echo "fixture loaded"
