#!/usr/bin/env bash
# Cài qadept một lần trên máy: kiểm Python và Docker, tạo môi trường Python, build image agent.
# Chạy từ thư mục gốc của repo:  ./scripts/setup.sh      (build lại image: ./scripts/setup.sh --rebuild)
set -euo pipefail
cd "$(dirname "$0")/.."
IMAGE=bench-agent:3
ok()   { printf '[ok  ] %s\n' "$*"; }
fail() { printf '[fail] %s\n' "$*" >&2; exit 1; }

# 1. Python 3.11 trở lên
PY=${PYTHON:-python3}
command -v "$PY" >/dev/null || fail "không thấy python3. Cài Python 3.11+ (macOS: brew install python@3.12)."
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || fail "cần Python 3.11+, đang có $("$PY" -V). Đặt biến PYTHON=đường/dẫn/python3.12 rồi chạy lại."
ok "python: $("$PY" -V)"

# 2. Docker đang chạy
command -v docker >/dev/null || fail "không thấy lệnh docker. Cài Docker Desktop (https://docs.docker.com/desktop/) rồi mở nó."
docker info >/dev/null 2>&1 || fail "Docker chưa chạy. Mở Docker Desktop, đợi biểu tượng báo 'running', rồi chạy lại."
ok "docker: $(docker version --format '{{.Server.Version}}')"

# 3. Môi trường Python riêng trong .venv, cài lệnh qadept
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -e '.[dev]'
ok "qadept: $(.venv/bin/qadept --help >/dev/null && echo 'đã cài trong .venv')"

# 4. Image cho session agent và proxy (khoảng 1,7 GB, lần đầu mất 5 đến 10 phút)
if [ "${1:-}" = "--rebuild" ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "build image $IMAGE ..."
  docker build -t "$IMAGE" -f docker/agent.Dockerfile docker
fi
ok "image: $IMAGE có sẵn"

cat <<'MSG'

Xong. Mỗi lần mở terminal mới:
  source .venv/bin/activate
Đặt xác thực model (một trong các bộ, xem docs/RUNBOOK.md mục 2), ví dụ:
  export ANTHROPIC_API_KEY=...
Rồi kiểm và chạy theo docs/RUNBOOK.md mục 4:
  qadept init --dir targets/example/service-a --name service-a
  qadept preflight --config targets/example/service-a/qadept.yaml
MSG
