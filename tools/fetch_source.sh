#!/bin/bash
# Lấy source Mealie đúng bản build (v3.0.0), không history. Chưa chạy: cần anh cho phép tải.
set -euo pipefail
D="$(cd "$(dirname "$0")/.." && pwd)/eval/cases/mealie-multi-eval/source"
[ -e "$D" ] && { echo "đã có $D, dừng"; exit 1; }
git clone --depth 1 --branch v3.0.0 https://github.com/mealie-recipes/mealie "$D"
rm -rf "$D/.git"
V=$(grep -m1 '^version' "$D/pyproject.toml" | sed 's/.*"\(.*\)"/\1/')
echo "pyproject version: $V (image: ghcr.io/mealie-recipes/mealie:v3.0.0)"
