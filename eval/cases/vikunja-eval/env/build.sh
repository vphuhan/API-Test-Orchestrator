#!/bin/bash
# Chạy trước compose up: dựng image m2-vikunja-planted:0.22.1 từ source/ nếu máy chưa có (lần đầu khoảng 3 đến 5 phút).
set -euo pipefail
IMG=m2-vikunja-planted:0.22.1
docker image inspect "$IMG" >/dev/null 2>&1 && exit 0
docker build -f "$BENCH_CASE_DIR/env/Dockerfile.planted" -t "$IMG" "$BENCH_CASE_DIR/source"
