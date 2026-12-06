#!/usr/bin/env bash
# 把报告站挂到现有 Tailscale Funnel 的 /agent-report 路径。
# 环境变量可覆盖默认值，便于换机器。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="${TAILSCALE_CLI:-/vol1/@appcenter/tailscale/bin/tailscale}"
SOCK="${TAILSCALE_SOCKET:-/vol1/@appdata/tailscale/tailscaled.sock}"
MOUNT="${FUNNEL_PATH:-/agent-report}"
PORT="${REPORT_PORT:-8001}"

SUDO=""
if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi

$SUDO "$CLI" --socket="$SOCK" funnel --https=443 --set-path="$MOUNT" "127.0.0.1:$PORT"
"$CLI" --socket="$SOCK" funnel status
