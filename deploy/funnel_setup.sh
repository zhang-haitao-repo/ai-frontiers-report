#!/usr/bin/env bash
# 把报告站挂到现有 Tailscale Funnel 的 /agent-report 路径。
# 环境变量可覆盖默认值，便于换机器。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="${TAILSCALE_CLI:-/vol1/@appcenter/tailscale/bin/tailscale}"
SOCK="${TAILSCALE_SOCKET:-/vol1/@appdata/tailscale/tailscaled.sock}"
MOUNT="${FUNNEL_PATH:-/agent-report}"
PORT="${REPORT_PORT:-8001}"

if ! "$CLI" --socket="$SOCK" funnel --bg --set-path="$MOUNT" "127.0.0.1:$PORT" 2>/tmp/aifr-funnel.err; then
  echo "挂载失败。常见两种情况："
  echo "  1) listener already exists -> 先 reset 并重建原根路径："
  echo "       $CLI --socket=$SOCK funnel reset"
  echo "       $CLI --socket=$SOCK funnel --bg 127.0.0.1:8080"
  echo "       $CLI --socket=$SOCK funnel --bg --set-path=$MOUNT 127.0.0.1:$PORT"
  echo "  2) Access denied -> 先授权 operator："
  echo "       sudo $CLI --socket=$SOCK set --operator=\$(whoami)"
  cat /tmp/aifr-funnel.err
  exit 1
fi
"$CLI" --socket="$SOCK" funnel status
