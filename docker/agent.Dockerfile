# Môi trường cách ly cho agent và tool: chỉ thấy /work (input của case), chỉ gọi service qua proxy.
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pip curl jq ca-certificates git procps \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/tools && /opt/tools/bin/pip install --no-cache-dir \
      schemathesis==4.33.4 requests httpx pyyaml
ARG CODEX_VERSION=0.155.1
RUN npm install -g @openai/codex@${CODEX_VERSION} && npm cache clean --force
ENV PATH=/opt/tools/bin:$PATH
WORKDIR /work
# Codex chạy lệnh bằng `bash -lc`; login shell đọc /etc/profile và đặt lại PATH, làm mất /opt/tools/bin.
# Thêm vào profile.d để agent thấy st, schemathesis và python có requests/httpx (sửa ngày 18/11, image :2).
RUN echo 'export PATH=/opt/tools/bin:$PATH' > /etc/profile.d/00-tools.sh
# 25/11: agent `claude-container` (harness/claude_local.py) chạy Claude Code trong container; xác thực bằng biến môi
# trường truyền lúc chạy (ANTHROPIC_API_KEY hoặc CLAUDE_CODE_OAUTH_TOKEN), không có credential nào trong image.
# Image mới gắn tag bench-agent:3; variant cũ vẫn dùng bench-agent:2.
ARG CLAUDE_CODE_VERSION=2.1.318
RUN npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} && npm cache clean --force
