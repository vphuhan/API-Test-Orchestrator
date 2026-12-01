#!/bin/bash
# Chạy một lần sau compose up: chờ API, nạp fixture qua API (container bench-agent trên mạng svc), chép DB làm template.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
run_py() { docker run --rm -i --network "${BENCH_PROJECT}_svc" -e BASE=http://sut:3456/api/v1 --entrypoint python3 bench-agent:3 "$@"; }
for i in $(seq 1 60); do
  run_py -c "import urllib.request as u; u.urlopen('http://sut:3456/api/v1/info', timeout=5)" >/dev/null 2>&1 && break
  sleep 3
done
run_py - < "$BENCH_CASE_DIR/env/fixture.py" > "$BENCH_CASE_DIR/env/.fixture-out.json"
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U vikunja -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS vikunja_fixture WITH (FORCE);" -c "CREATE DATABASE vikunja_fixture TEMPLATE vikunja OWNER vikunja;"
dc start sut >/dev/null 2>&1
echo "fixture loaded"
