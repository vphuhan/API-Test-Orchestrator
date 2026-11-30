#!/bin/bash
# Chạy một lần sau compose up: chờ migrate xong, nạp fixture, chép DB làm template để reset.
set -euo pipefail
dc() { docker compose -p "$BENCH_PROJECT" -f "${BENCH_COMPOSE:-$BENCH_CASE_DIR/env/compose.yml}" "$@"; }
for i in $(seq 1 120); do
  dc exec -T sut sh -c "cd /opt/netbox/netbox && /opt/netbox/venv/bin/python manage.py migrate --check" >/dev/null 2>&1 && break
  sleep 3
done
dc cp "$BENCH_CASE_DIR/env/fixture.py" sut:/tmp/fixture.py
dc exec -T sut sh -c "cd /opt/netbox/netbox && /opt/netbox/venv/bin/python manage.py shell -c \"exec(open('/tmp/fixture.py').read())\""
dc stop sut >/dev/null 2>&1
dc exec -T db psql -U netbox -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS netbox_fixture WITH (FORCE);" -c "CREATE DATABASE netbox_fixture TEMPLATE netbox OWNER netbox;"
dc start sut >/dev/null 2>&1
echo "fixture loaded"
