#!/bin/bash
# upstream_check, diff_replay: sau khi bản mới nâng schema DB lúc khởi động, chép DB đã nâng làm template để reset.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U vikunja -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS vikunja_fixture WITH (FORCE);" -c "CREATE DATABASE vikunja_fixture TEMPLATE vikunja OWNER vikunja;"
dc start sut >/dev/null 2>&1
