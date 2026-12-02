#!/bin/bash
# Chạy trước compose up: dựng image m2-gitea-planted:1.24.0 từ source/ nếu máy chưa có (lần đầu khoảng 5 đến 10 phút).
set -euo pipefail
IMG=m2-gitea-planted:1.24.0
docker image inspect "$IMG" >/dev/null 2>&1 && exit 0
docker build -f "$BENCH_CASE_DIR/env/Dockerfile.planted" -t "$IMG" "$BENCH_CASE_DIR/source"
