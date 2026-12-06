# AI Frontiers Report

每天自动生成并展示 Agent 领域有影响力论文/博客/论坛的**中文深度解析**，面向想系统学习 AI 的读者。前后端分离，静态数据 + 轻量 API，挂在当前 Tailscale Funnel 下访问。

## 目录结构（与环境无关，纳入 git）

```
config/topics.json          管理员控制选题方向（改完下次更新生效）
config/settings.example.json 环境配置模板（复制为 settings.json 后填本机值）
backend/                     Python 标准库 HTTP API + 静态文件托管
frontend/                    纯 HTML/CSS/JS 阅读界面
scripts/                     自动化：arXiv 抓取 + 解析生成 + 每日入口
data/                        每日报告 JSON（按日期命名，纳入版本管理）
doc/<内容主题>/<YYYY-MM>/    三格式导出：MD / HTML / PDF，文件名带论文标题关键词
deploy/                      部署脚本模板（Funnel / cron / systemd）
```

## 快速开始

```bash
# 1. 环境配置（首次）
cp config/settings.example.json config/settings.json
# 按需修改端口、CLI 路径、Funnel 路径

# 2. 本地预览
python3 backend/server.py
# 打开 http://127.0.0.1:8001/

# 3. 手动生成一天的报告
python3 scripts/daily_update.py

# 4. 部署到 Funnel（路径见 deploy/funnel_setup.sh）
bash deploy/funnel_setup.sh

# 5. 安装定时任务（见 deploy/setup_cron.sh）
bash deploy/setup_cron.sh
```

## 管理员如何控制选题

编辑 `config/topics.json`：

- `sources.arxiv`：是否抓 arXiv（主来源）
- `arxiv.categories`：arXiv 分类，如 `cs.AI`、`cs.CL`
- `arxiv.keywords`：关键词，命中越多优先级越高
- `arxiv.exclude_keywords`：排除词
- `arxiv.max_papers_per_day`：每天最多解析几篇
- `focus_areas`：给生成解析的 LLM 的主题提示

修改后下一次定时任务自动生效，无需改代码。

## 内容标准

每条解析 500 字以上，中文、通用词汇，结构固定：

> 背景 → 核心方法 → 关键结论 → 一句话解读 → 实践建议 → 原文链接

目的是让非专业读者也能看懂，而不是堆术语。

## 数据流

1. `scripts/arxiv_fetch.py` 调 arXiv API 抓最近论文
2. `scripts/report_generator.py` 调 `codebuddy -p` 生成解析
3. `scripts/daily_update.py` 汇总写入 `data/YYYY-MM-DD.json` 并更新 `data/index.json`
4. 后端读 `data/` 提供 API，前端 fetch 渲染
