#!/bin/bash
# Đưa Gitea về fixture: dừng app, tạo lại DB từ template, trả volume data (repo git, tệp đính kèm, hàng đợi) về bản chụp,
# khởi động lại (cache trong bộ nhớ của app bị xóa theo).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U gitea -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS gitea WITH (FORCE);" -c "CREATE DATABASE gitea TEMPLATE gitea_fixture OWNER gitea;"
dc run --rm --no-deps -T --entrypoint sh sut -c "cd /data && find . -mindepth 1 -maxdepth 1 ! -name .fixture.tar ! -name gitea -exec rm -rf {} + && find ./gitea -mindepth 1 -maxdepth 1 ! -name conf -exec rm -rf {} + && tar xf .fixture.tar" >/dev/null
dc start sut >/dev/null 2>&1
