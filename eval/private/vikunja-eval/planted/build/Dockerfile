# syntax=docker/dockerfile:1
# Grader (02/12/2026): dựng m2-vikunja-planted:0.22.1 từ eval/cases/vikunja-eval/source (đã áp patch lỗi cài sẵn).
# Chỉ build lại binary, giữ nguyên lớp chạy của image chính thức vikunja/api:0.22.1 (entrypoint, user, thư mục files).
#   docker build -f eval/private/vikunja-eval/planted/build/Dockerfile -t m2-vikunja-planted:0.22.1 eval/cases/vikunja-eval/source
FROM golang:1.21-alpine AS builder
RUN apk add --no-cache gcc musl-dev
WORKDIR /src
COPY go.mod go.sum ./
RUN --mount=type=cache,target=/go/pkg/mod go mod download
COPY . ./
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=1 go build -tags "" -trimpath \
    -ldflags '-s -w -X "code.vikunja.io/api/pkg/version.Version=v0.22.1" -X "main.Tags="' \
    -o /out/vikunja .

FROM vikunja/api:0.22.1
COPY --from=builder /out/vikunja /app/vikunja/vikunja
