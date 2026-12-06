#!/usr/bin/env bash
# 把报告站挂到现有 Tailscale Funnel 的 /agent-report 路径。
# 环境变量可覆盖默认值，便于换机器。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="${TAILSCALE_CLI:-/vol1/@appcenter/tailscale/bin/tailscale}"
SOCK="${TAILSCALE_SOCKET:-/vol1/@appdata/tailscale/tailscaled.sock}"
MOUNT="${FUNNEL_PATH:-/agent-report}"
PORT="${REPORT_PORT:-8001}"

if [ "$(id -u)" -eq 0 ]; then
  "$CLI" --socket="$SOCK" funnel --https=443 --set-path="$MOUNT" "127.0.0.1:$PORT"
else
  if ! "$CLI" --socket="$SOCK" funnel --https=443 --set-path="$MOUNT" "127.0.0.1:$PORT" 2>/tmp/aifr-funnel.err; then
    echo "需要 root 权限。二选一："
    echo "  1) 设置 operator（之后免 sudo）："
    echo "       sudo $CLI --socket=$SOCK set --operator=$(whoami)"
    echo "  2) 直接手动挂载："
    echo "       sudo $CLI --socket=$SOCK funnel --https=443 --set-path=$MOUNT 127.0.0.1:$PORT"
    echo "然后重新运行本脚本。"
    cat /tmp/aifr-funnel.err
    exit 1
  fi
fi
"$CLI" --socket="$SOCK" funnel status
