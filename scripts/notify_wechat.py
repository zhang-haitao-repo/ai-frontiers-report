# -*- coding: utf-8 -*-
"""每日报告生成后推送到飞书群机器人（也兼容 Server酱）。

在 config/settings.json 配置（二选一）：
  "notify": {
    "feishu_webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx"
  }
或
  "notify": { "serverchan_sendkey": "SCT开头你的SendKey" }

未配置或推送失败都不会中断主流程（cron 脚本里用 || true 兜底）。
"""
import base64
import hashlib
import hmac
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage


def settings():
    try:
        return json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def today():
    return datetime.now(tz=timedelta(hours=8)).strftime("%Y-%m-%d")


def build_content(date, data, base_url=None):
    items = data.get("items", [])
    title = "每日论文报告 · %s" % date
    lines = ["今日精选 %d 篇：" % len(items)]
    for i, item in enumerate(items, 1):
        lines.append("%d. %s（%s）" % (i, item.get("title", ""), item.get("track", "")))
    lines.append("查看：" + (base_url or storage.public_base_url()))
    return title, "\n".join(lines)


def post_json(url, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", "replace")


def send_feishu(webhook, secret, date, data, base_url=None):
    title, text = build_content(date, data, base_url)
    # post 富文本：标题 + 逐行正文；飞书 msg_type=post
    content = [[{"tag": "text", "text": line}] for line in text.split("\n")]
    payload = {
        "msg_type": "post",
        "content": {"post": {"zh_cn": {"title": title, "content": content}}},
    }
    if secret:
        ts = str(int(time.time()))
        string_to_sign = "%s\n%s" % (ts, secret)
        # 飞书官方：key = string_to_sign，data = 空字符串
        sign = base64.b64encode(
            hmac.new(string_to_sign.encode("utf-8"), b"",
                     digestmod=hashlib.sha256).digest()
        ).decode("utf-8")
        payload["timestamp"] = ts
        payload["sign"] = sign
    result = post_json(webhook, payload)
    try:
        parsed = json.loads(result)
        if parsed.get("StatusCode") == 0 or parsed.get("code") == 0:
            return True, "飞书推送成功"
        return False, "飞书返回错误：%s" % result[:200]
    except Exception:
        return False, "飞书返回异常：%s" % result[:200]


def send_serverchan(key, date, data, base_url=None):
    title, text = build_content(date, data, base_url)
    url = "https://sctapi.ftqq.com/%s.send" % key
    payload = urllib.parse.urlencode({"title": title, "desp": text}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        result = json.loads(resp.read().decode("utf-8", "replace"))
    if result.get("code") == 0:
        return True, "Server酱推送成功"
    return False, "Server酱返回错误：%s" % result


def main():
    cfg = settings()
    notify = cfg.get("notify") or {}
    feishu = (notify.get("feishu_webhook") or "").strip()
    feishu_secret = (notify.get("feishu_secret") or "").strip()
    sct = (notify.get("serverchan_sendkey") or "").strip()
    if not feishu and not sct:
        print("未配置 notify.feishu_webhook / serverchan_sendkey，跳过推送")
        return 0

    date = sys.argv[1] if len(sys.argv) > 1 else today()
    path = ROOT / "data" / (date + ".json")
    if not path.exists():
        print("报告不存在：%s，跳过推送" % path)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))

    base_url = storage.public_base_url()
    ok = True
    if feishu:
        success, msg = send_feishu(feishu, feishu_secret, date, data, base_url)
        print(msg)
        ok = ok and success
    if sct:
        try:
            success, msg = send_serverchan(sct, date, data, base_url)
            print(msg)
            ok = ok and success
        except Exception as exc:
            print("Server酱推送失败：%s" % exc)
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
