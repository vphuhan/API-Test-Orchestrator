#!/bin/bash
# Chạy một lần sau compose up: chờ API, tạo admin site bằng CLI, nạp fixture qua API (container bench-agent trên mạng
# svc), đặt token cố định, rồi chụp trạng thái: DB template gitea_fixture và bản tar của volume data (repo git trên đĩa).
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
run_py() { docker run --rm -i --network "${BENCH_PROJECT}_svc" -e BASE=http://sut:3000/api/v1 --entrypoint python3 bench-agent:3 "$@"; }
for i in $(seq 1 80); do
  run_py -c "import urllib.request as u; u.urlopen('http://sut:3000/api/v1/version', timeout=5)" >/dev/null 2>&1 && break
  sleep 3
done
dc exec -T -u git sut gitea admin user create --admin --username admin --password admin-bench-pw-1 \
  --email admin@bench.test --must-change-password=false >/dev/null
OUT="$BENCH_CASE_DIR/env/.fixture-out.json"
run_py - < "$BENCH_CASE_DIR/env/fixture.py" > "$OUT"
python3 -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1]))['sql']))" "$OUT" \
  | dc exec -T db psql -U gitea -d gitea -v ON_ERROR_STOP=1 -q
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U gitea -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS gitea_fixture WITH (FORCE);" -c "CREATE DATABASE gitea_fixture TEMPLATE gitea OWNER gitea;"
dc run --rm --no-deps -T --entrypoint sh sut -c "rm -f /data/.fixture.tar && tar cf /tmp/f.tar -C /data --exclude=./gitea/conf --exclude=./gitea/log . && mv /tmp/f.tar /data/.fixture.tar" >/dev/null
dc start sut >/dev/null 2>&1
echo "fixture loaded"
