# AI Frontiers Report

每天自动生成并展示 Agent 领域有影响力论文/博客/论坛的**中文深度解析**，面向想系统学习 AI 的读者。前后端分离，静态数据 + 轻量 API，本地即可运行，也可自行部署到任意 HTTPS 入口。

> 本项目以 MIT 许可证开源。中文解析与评分均由 AI 自动生成、**未人工核验**，引用具体数字请回原文核对。

## 这个项目做什么

```
每天 08:00  ──▶  抓 arXiv 新论文  ──▶  AI 基于全文写 2000+ 字中文拆解
                                          + 6 维评分 + 证据锚点 + 独立盲评
                                              │
                        ┌─────────────────────┼──────────────────────┐
                        ▼                     ▼                      ▼
                 网站在线阅读            doc/ 三格式归档          专题 / 排行 / 统计
              (今日/全部/专题/统计)    (MD / HTML / PDF)        (跨日期知识库)
```

读者可以在线按方向筛选、看 6 维评分与雷达图、跨日排行、收藏论文、读每月一个主题的专题深挖，也能直接下载 Markdown / HTML / PDF 离线阅读。

## 系统架构

```mermaid
flowchart LR
  subgraph Sources["数据源"]
    ARXIV["arXiv API<br/>+ HTML 全文"]
    OPENALEX["OpenAlex<br/>引用代理"]
  end
  subgraph Pipeline["自动化管线 (scripts/)"]
    FETCH["arxiv_fetch.py<br/>候选抓取 + 去重"]
    GEN["report_generator.py<br/>全文解析 + claim_anchors<br/>+ 独立盲评 6 维打分"]
    VERIFY["verify_claims.py<br/>数字核对"]
    DAILY["daily_update.py<br/>每日入口 + 多样性"]
    EXPORT["export_report.py<br/>MD / HTML / PDF"]
  end
  subgraph Storage["数据层 (data/)"]
    JSON["每日报告 JSON<br/>+ index.json"]
    DOCS["doc/主题/月份/<br/>三格式文件"]
    SPECIAL["special-reports.json<br/>专题 living survey"]
  end
  subgraph Serving["服务层"]
    API["backend/server.py<br/>REST API + 静态托管"]
    FRONT["frontend/<br/>今日·全部·排行·统计·专题"]
    FUNNEL["任意 HTTPS 入口<br/>（可选 Tailscale Funnel）"]
  end
  ARXIV --> FETCH --> GEN --> VERIFY --> DAILY
  OPENALEX --> GEN
  DAILY --> JSON
  JSON --> EXPORT --> DOCS
  JSON --> SPECIAL
  JSON --> API
  SPECIAL --> API
  API --> FRONT --> FUNNEL
```

## 每日更新流程

```mermaid
sequenceDiagram
  participant C as cron (08:00)
  participant F as arxiv_fetch
  participant G as report_generator
  participant V as verify_claims
  participant D as daily_update
  participant E as export_report
  C->>F: 抓近一年候选 + 排除已收录
  F-->>D: 候选论文 + HTML 全文
  D->>G: 生成深度解析 + 证据锚点
  G->>G: 独立盲评 pass 打 6 维分
  G-->>V: findings + claim_anchors
  V->>V: 数字/表号核对全文
  V-->>D: 校验结果
  D->>D: 按规范编号去重 + 跨日多样性
  D->>E: 当日报告
  E->>E: 按主题/月份导出 MD·HTML·PDF
```

## 界面预览

| 今日导读 | 深度解析（展开） |
|---|---|
| ![今日导读](docs/images/today.png) | ![深度解析](docs/images/detail.png) |

| 全部解析 | 全局统计与 6 维雷达 |
|---|---|
| ![全部解析](docs/images/all.png) | ![全局统计](docs/images/stats.png) |

| 专题报告 | 移动端 |
|---|---|
| ![专题报告](docs/images/specials.png) | ![移动端](docs/images/mobile.png) |

## 目录结构

```
config/topics.json           管理员控制选题方向（改完下次更新生效）
config/settings.example.json 环境配置模板（复制为 settings.json 后填本机值）
backend/                     Python 标准库 HTTP API + 静态文件托管
frontend/                    纯 HTML/CSS/JS 阅读界面
scripts/                     自动化：arXiv 抓取 + 解析生成 + 每日入口 + 导出
data/                        每日报告 JSON（按日期命名，纳入版本管理）
doc/<内容主题>/<YYYY-MM>/    三格式导出：MD / HTML / PDF，文件名带论文标题关键词
deploy/                      部署脚本模板（Funnel / cron / systemd）
requirements.txt             Python 依赖（requests、fpdf2）
CONTRIBUTING.md              贡献指南
.github/workflows/ci.yml     语法检查与离线回归测试
```

## 快速开始

```bash
# 1. 安装依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. 环境配置（首次）
cp config/settings.example.json config/settings.json
# 按需修改端口、LLM 后端、导出字体、通知 webhook

# 3. 本地预览（使用仓库自带的示例数据）
python3 backend/server.py
# 打开 http://127.0.0.1:8001/

# 4. 离线自检
python3 scripts/regression_test.py
```

### 配置 LLM 后端

`config/settings.json` 的 `llm.provider` 决定解析与盲评调用哪个模型（默认 `"cli"`）：

| provider | 说明 | 关键配置 |
|---|---|---|
| `"openai"` | 任意 OpenAI-compatible `/chat/completions` 服务，仅用标准库调用 | `api_base`、`api_key_env`（默认 `OPENAI_API_KEY`）、`model`、`fallback_model` |
| `"cli"` | 调用命令行工具的无头模式（兼容旧配置 `codebuddy_cli`） | `cli`、`cli_model`、`cli_fallback_model` |

使用 `"openai"` 时，密钥只从环境变量读取，不写入配置文件或仓库：

```bash
export OPENAI_API_KEY="your-key"
python3 scripts/daily_update.py
```

### 生成与部署（可选）

```bash
# 手动生成一天的报告
python3 scripts/daily_update.py

# 挂载到 Tailscale Funnel（路径见 deploy/funnel_setup.sh）
bash deploy/funnel_setup.sh

# 安装每日定时任务（见 deploy/setup_cron.sh）
bash deploy/setup_cron.sh
```

公网部署时建议在 `settings.json` 中设置 `server.public_url`（如 `https://your-domain.example/agent-report/`），用于生成 RSS 与通知消息中的正确链接；未设置时服务端会按请求 `Host` 自动推导。 systemd 用户服务示例见 `deploy/ai-frontiers-report.service`，按实际克隆路径调整即可。

## 配置与内容控制

- **选题**：编辑 `config/topics.json`
  - `sources.arxiv`：是否抓 arXiv（主来源）
  - `arxiv.categories`：arXiv 分类，如 `cs.AI`、`cs.CL`
  - `arxiv.keywords`：关键词，命中越多优先级越高
  - `arxiv.exclude_keywords`：排除词
  - `arxiv.max_papers_per_day`：每天最多解析几篇
  - `focus_areas`：给生成解析的 LLM 的主题提示
  - `tag_vocabulary`：受控词表，规范名与别名
  - `scoring_rubric`：6 维 1/3/5 锚点与方法论说明

  修改后下一次定时任务自动生效，无需改代码。

- **通知**：在 `settings.json` 的 `notify` 中填飞书群机器人 `feishu_webhook` / `feishu_secret`，或 Server酱 `serverchan_sendkey`；未配置则跳过推送。

- **导出字体**：`export.font` 留空时自动探测常见中文字体；找不到中文字体时 PDF 会退回 Helvetica，中文无法正常显示，建议显式配置本机 TTF 路径。

## 内容标准

每条解析 2000-2500 字，中文、通用词汇，结构化字段完整：

> 核心思路 → 背景 → 方法详解 → 实验设置 → 关键结论 → 局限与争议 → 与已有工作的关系 → 一句话解读 → 用户/开发者建议 → 6 维评分与依据 → 原文链接

解析与评分由 AI 基于 arXiv 全文自动生成，元数据来自 arXiv API；生成后附 `claim_anchors`（章节/表号）并经 `scripts/verify_claims.py` 数字核对，评分走独立盲评 pass 并逐维记录 `score_reasons`。页面明示「未人工核验」，引用具体数字仍须回原文核对。

## 数据治理与研究者接口

- **规范去重**：以 arXiv 基础编号（去 `vN`）作为 canonical key，同一论文只保留最新一份权威解析进入统计；历史解析保留在 `alternate_analyses` 与日报的 `duplicate_of` 标记中。
- **受控词表**：`config/topics.json` 的 `tag_vocabulary` 定义规范名与别名，`backend/storage.py` 统一归一化，避免同义标签分裂。
- **评分标准**：`config/topics.json` 的 `scoring_rubric` 给出 6 维 1/3/5 锚点与方法论说明（独立盲评 pass + `score_reasons`，尚无人工 gold set 校准）。
- **API**：`/api/catalog`、`/api/paper/<id>`、`/api/bibtex/<id>`、`/api/search?q=`、`/api/stats`、`/api/feed.xml`（RSS）、`/api/docs`（完整列表）。
- **深链**：`#/paper/<id>`、`#/date/YYYY-MM-DD`、`#/today`、`#/all`、`#/stats`、`#/specials`。

## 数据来源与免责声明

- **元数据**（标题、作者、arXiv 编号、链接）来自 arXiv API；**全文节选**来自 arXiv HTML 页面；引用代理使用 OpenAlex。
- `data/` 与 `doc/` 中的中文解析、6 维评分与专题内容均由 AI 自动生成，**未经人工逐条核验**，也尚无人工 gold set 校准评分者间一致性；仅作学习索引，不构成学术引用或投资/决策依据。
- `doc/` 存放的是本项目的中文解析报告（MD / HTML / PDF），**不包含 arXiv 论文原文**；论文版权归各自作者/出版方所有，请通过原文链接查阅。
- 仓库内随附的 `data/` 与 `doc/` 是示例历史数据，会随每日任务持续增长。自行 fork 长期运行时，建议将每日生成的数据放在独立分支、Git LFS 或对象存储中，避免主仓库体积无限膨胀。

## 数据流

1. `scripts/arxiv_fetch.py` 调 arXiv API 抓近一年候选，按历史规范编号排除已收录论文，并抓 arXiv HTML 全文供解析与核对
2. `scripts/report_generator.py` 基于全文生成解析与 `claim_anchors`，独立盲评 pass 产出 6 维评分与 `score_reasons`；`scripts/verify_claims.py` 核对数字与锚点
3. `scripts/daily_update.py` 汇总写入 `data/YYYY-MM-DD.json` 并更新 `data/index.json`，兼顾跨日多样性与 track 均衡
4. 后端读 `data/` 做规范去重、标签归一化与溯源标注后提供 API，前端 fetch 渲染

## 贡献与许可证

欢迎提交 Issue 和 PR，详见 [CONTRIBUTING.md](CONTRIBUTING.md)。CI 会自动执行语法检查与离线回归测试。

本项目采用 [MIT 许可证](LICENSE)。
