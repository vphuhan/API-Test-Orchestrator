#!/bin/bash
# Đưa VAmPI về dữ liệu mẫu: /createdb xóa và tạo lại toàn bộ bảng (gọi trong container, không qua proxy).
# BENCH_RESET=warm và full giống nhau (không có file hay trạng thái nào khác).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc exec -T sut python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/createdb')" >/dev/null
