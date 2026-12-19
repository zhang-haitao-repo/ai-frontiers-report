#!/usr/bin/env bash
# 每日生成 + 自动提交推送，供 cron 调用。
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

# 有文件变化才提交
if [ -n "$($GIT status --porcelain)" ]; then
  $GIT add -A
  $GIT commit -m "Auto-commit daily report $(date +%F)"
fi

# 推送本地领先远程的提交（包含上次推送失败后的重试）
if $GIT log --oneline origin/main..HEAD | grep -q .; then
  $GIT -c credential.helper='store --file=/home/zht/.git-credentials' push origin main
fi

# 微信推送（Server酱）。未配置 SendKey 时脚本自行跳过；推送失败不影响报告流程
/usr/bin/python3 scripts/notify_wechat.py "$(date +%F)" || true
