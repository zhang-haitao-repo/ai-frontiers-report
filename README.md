# AI Frontiers Report

每天自动生成并展示 Agent 领域有影响力论文/博客/论坛的**中文深度解析**，面向想系统学习 AI 的读者。前后端分离，静态数据 + 轻量 API，挂在当前 Tailscale Funnel 下访问。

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
    FUNNEL["Tailscale Funnel<br/>公网 HTTPS"]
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

每条解析 2000-2500 字，中文、通用词汇，结构化字段完整：

> 核心思路 → 背景 → 方法详解 → 实验设置 → 关键结论 → 局限与争议 → 与已有工作的关系 → 一句话解读 → 用户/开发者建议 → 6 维评分与依据 → 原文链接

解析与评分由 AI 基于 arXiv 全文自动生成，元数据来自 arXiv API；生成后附 `claim_anchors`（章节/表号）并经 `scripts/verify_claims.py` 数字核对，评分走独立盲评 pass 并逐维记录 `score_reasons`。页面明示「未人工核验」，引用具体数字仍须回原文核对。

## 数据治理与研究者接口

- **规范去重**：以 arXiv 基础编号（去 `vN`）作为 canonical key，同一论文只保留最新一份权威解析进入统计；历史解析保留在 `alternate_analyses` 与日报的 `duplicate_of` 标记中。
- **受控词表**：`config/topics.json` 的 `tag_vocabulary` 定义规范名与别名，`backend/storage.py` 统一归一化，避免同义标签分裂。
- **评分标准**：`config/topics.json` 的 `scoring_rubric` 给出 6 维 1/3/5 锚点与方法论说明（独立盲评 pass + `score_reasons`，尚无人工 gold set 校准）。
- **API**：`/api/catalog`、`/api/paper/<id>`、`/api/bibtex/<id>`、`/api/search?q=`、`/api/stats`、`/api/feed.xml`（RSS）、`/api/docs`（完整列表）。
- **深链**：`#/paper/<id>`、`#/date/YYYY-MM-DD`、`#/today`、`#/all`、`#/stats`、`#/specials`。

## 数据流

1. `scripts/arxiv_fetch.py` 调 arXiv API 抓近一年候选，按历史规范编号排除已收录论文，并抓 arXiv HTML 全文供解析与核对
2. `scripts/report_generator.py` 基于全文生成解析与 `claim_anchors`，独立盲评 pass 产出 6 维评分与 `score_reasons`；`scripts/verify_claims.py` 核对数字与锚点
3. `scripts/daily_update.py` 汇总写入 `data/YYYY-MM-DD.json` 并更新 `data/index.json`，兼顾跨日多样性与 track 均衡
4. 后端读 `data/` 做规范去重、标签归一化与溯源标注后提供 API，前端 fetch 渲染
