# 贡献指南

欢迎提交 Issue 和 PR。本项目用 MIT 许可证发布，贡献即表示同意以同一许可证授权你的改动。

## 本地开发

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/settings.example.json config/settings.json
python3 -m py_compile backend/*.py scripts/*.py
python3 scripts/regression_test.py
python3 backend/server.py   # http://127.0.0.1:8001/
```

`config/settings.json` 已被 `.gitignore` 忽略；所有密钥（如 LLM API Key、飞书 Webhook）只通过环境变量或本机配置提供，不要提交到仓库。

## 运行每日管线

在 `config/settings.json` 中选择 LLM 后端：

- `llm.provider = "openai"`：任意 OpenAI-compatible `/chat/completions` 服务，密钥放在 `llm.api_key_env` 指定的环境变量中
- `llm.provider = "cli"`：调用 `llm.cli` 指定的命令行工具（默认 `codebuddy`）

然后执行 `python3 scripts/daily_update.py`。选题方向、分类词表与评分 rubric 在 `config/topics.json` 中维护。

## 提交规范

- 保持 `data/` 与 `doc/` 中已有历史数据不变，除非你在修复明确的数据错误；新报告由每日任务生成
- 涉及解析结构、评分或导出逻辑的改动，请一并更新 `scripts/regression_test.py`
- 不要提交个人信息、内网域名、Tailscale 地址或私钥

## 内容说明

`data/` 与 `doc/` 中的中文解析由 AI 基于 arXiv 元数据与全文自动生成，未人工核验；元数据来自 arXiv API，引用具体数字请回原文核对。详见 README 的「数据来源与免责声明」。
