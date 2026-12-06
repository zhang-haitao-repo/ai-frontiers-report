#!/usr/bin/env bash
# 安装每日定时更新任务（先移除旧条目，幂等）。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCHEDULE="${REPORT_CRON:-0 8 * * *}"
LINE="$SCHEDULE /usr/bin/python3 $REPO/scripts/daily_update.py >> $REPO/logs/daily.log 2>&1"

( crontab -l 2>/dev/null | grep -v 'ai-frontiers-report' || true; echo "$LINE" ) | crontab -
echo "已安装定时任务："
crontab -l | grep 'ai-frontiers-report'
