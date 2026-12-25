#!/usr/bin/env bash
# 每日生成 + 飞书通知 + 自动提交并经 GitHub API 推送，供 cron 调用。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GIT=/usr/bin/git
cd "$REPO"

# 生成失败则重试最多 3 次（每次间隔 2 分钟），避免 arXiv 临时限流导致当天断更
ok=0
for i in 1 2 3; do
  if /usr/bin/python3 scripts/daily_update.py; then ok=1; break; fi
  echo "第 $i 次生成失败，2 分钟后重试" >&2
  [ "$i" -lt 3 ] && sleep 120
done
[ "$ok" -eq 1 ] || { echo "生成三次均失败，本次跳过" >&2; exit 1; }

# 飞书通知放在 push 之前：避免 GitHub 推送失败导致通知被跳过；通知失败不影响主流程
/usr/bin/python3 scripts/notify_wechat.py "$(date +%F)" || true

# 有文件变化才提交
if [ -n "$($GIT status --porcelain)" ]; then
  $GIT add -A
  $GIT commit -m "Auto-commit daily report $(date +%F)"
fi

# 通过 GitHub REST API 推送（本机 github.com:443 不稳定，git push 常超时/被拒）
/usr/bin/python3 scripts/push_github_api.py
