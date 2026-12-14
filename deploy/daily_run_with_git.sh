#!/usr/bin/env bash
# 每日生成 + 自动提交推送，供 cron 调用。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GIT=/usr/bin/git
cd "$REPO"

# 生成失败则退出，不提交半成品
/usr/bin/python3 scripts/daily_update.py

# 有文件变化才提交
if [ -n "$($GIT status --porcelain)" ]; then
  $GIT add -A
  $GIT commit -m "Auto-commit daily report $(date +%F)"
fi

# 推送本地领先远程的提交（包含上次推送失败后的重试）
if $GIT log --oneline origin/main..HEAD | grep -q .; then
  $GIT -c credential.helper='store --file=/home/zht/.git-credentials' push origin main
fi
