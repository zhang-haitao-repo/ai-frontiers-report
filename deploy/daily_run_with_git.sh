#!/usr/bin/env bash
# 每日生成 + 通知 + 自动提交推送，供 cron 调用。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
GIT="${GIT:-git}"
cd "$REPO"

# 生成失败则重试最多 3 次（每次间隔 2 分钟），避免 arXiv 临时限流导致当天断更
ok=0
for i in 1 2 3; do
  if "$PYTHON" scripts/daily_update.py; then ok=1; break; fi
  echo "第 $i 次生成失败，2 分钟后重试" >&2
  [ "$i" -lt 3 ] && sleep 120
done
[ "$ok" -eq 1 ] || { echo "生成三次均失败，本次跳过" >&2; exit 1; }

# 通知放在 push 之前：避免推送失败导致通知被跳过；通知失败不影响主流程
"$PYTHON" scripts/notify_wechat.py "$(date +%F)" || true

# 有文件变化才提交并推送
if [ -n "$($GIT status --porcelain)" ]; then
  $GIT add -A
  $GIT commit -m "Auto-commit daily report $(date +%F)"
  # 本机可选放置 deploy/local/push_github_api.py 以绕开 github.com:443 不稳定；公开仓库默认 git push
  LOCAL_PUSH="$REPO/deploy/local/push_github_api.py"
  if [ -f "$LOCAL_PUSH" ]; then
    "$PYTHON" "$LOCAL_PUSH"
  else
    $GIT push
  fi
fi
