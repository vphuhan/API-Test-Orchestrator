#!/bin/bash
# upstream_check, diff_replay: sau khi bản mới nâng schema DB lúc khởi động, chép DB đã nâng làm template và chụp lại
# volume data để reset.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U gitea -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS gitea_fixture WITH (FORCE);" -c "CREATE DATABASE gitea_fixture TEMPLATE gitea OWNER gitea;"
dc run --rm --no-deps -T --entrypoint sh sut -c "rm -f /data/.fixture.tar && tar cf /tmp/f.tar -C /data --exclude=./gitea/conf --exclude=./gitea/log . && mv /tmp/f.tar /data/.fixture.tar" >/dev/null
dc start sut >/dev/null 2>&1
