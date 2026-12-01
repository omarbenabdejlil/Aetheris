# ==============================================================================
# Multi-stage Containerfile for Aetheris Edge Agent
# Produces ultra-lightweight, zero-dependency, stripped binary container (<10MB)
# ==============================================================================

FROM golang:1.20-alpine AS builder

WORKDIR /build

COPY go.mod ./
COPY cmd/ ./cmd/

# Statically compile with symbol stripping and build path removal
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build \
    -trimpath \
    -ldflags="-s -w -buildid=" \
    -o /build/aetheris-agent \
    cmd/aetheris-agent/main.go

# Minimal runtime stage
FROM alpine:3.19

RUN apk --no-cache add ca-certificates tzdata

WORKDIR /app
COPY --from=builder /build/aetheris-agent /usr/local/bin/aetheris-agent

ENTRYPOINT ["/usr/local/bin/aetheris-agent"]
