"""把网络搜集的 Agent 记忆机制资料按每日汇报格式入库，并完善专题报告。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIM = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")
DATE = "2026-12-08"

PAPERS = [
    {
        "id": "memgpt-2310.08560",
        "title": "MemGPT: Towards LLMs as Operating Systems",
        "source": "arXiv:2310.08560 · UC Berkeley",
        "authors": ["Charles Packer", "Sarah Wooders", "Kevin Lin", "Vivian Fang", "Ion Stoica"],
        "published": "2023-10-12",
        "url": "https://arxiv.org/abs/2310.08560",
        "code": "https://github.com/cpacker/MemGPT",
        "scores": {"importance": 5, "practicality": 4, "readability": 4, "reproducibility": 5, "impact": 5, "timeliness": 4},
        "oneline": "把大模型上下文当内存、外部存储当硬盘，用操作系统式分页制造无限上下文",
        "background": "大模型有个硬性限制：上下文窗口有限。无论模型多强，一旦对话太长或文档太大，早期的信息就会被挤出窗口，模型开始遗忘。直接把窗口做长代价极高（注意力计算随长度平方增长），而且研究发现长上下文模型也未必能有效利用这些信息。MemGPT 的出发点很巧妙：既然操作系统早就用虚拟内存解决了「程序比内存大」的问题，能不能让大模型也用类似的办法？它把有限的上下文窗口当作主存，把外部数据库当作硬盘，由模型自己决定什么时候把哪些内容换进来、换出去。",
        "method": "MemGPT 借用了操作系统的虚拟内存分页机制。它把上下文窗口划分为两部分：主上下文（模型当前能看到的）和外部上下文（存在数据库里的）。模型通过函数调用自主地在两者之间搬运数据——就像操作系统处理缺页中断一样，需要什么就调进来，不用的就换出去。系统还引入了事件驱动的控制流：当记忆快满时触发「内存压力」提醒，模型主动整理。这套设计让固定窗口的模型表现得像拥有无限上下文，能记住多轮对话、分析超长文档，并在长期交互中不断反思和演化。后续的 Letta 把它产品化，加入了可编辑的记忆块和睡眠时段计算。",
        "findings": [
            "在长文档分析和多会话聊天两个场景中，MemGPT 都能处理远超底层模型上下文窗口的内容，并展现出记住、反思、随交互演化的能力。",
            "函数调用让模型能链式多步检索，类比操作系统的一次缺页中断可以触发多次磁盘读写。",
            "后续 Sleep-time compute 工作显示，把深度思考挪到空闲时段，可在同等精度下把测试时计算量降到约五分之一。"
        ],
        "takeaway": "这项研究的核心启示是：突破限制不一定要把硬件做大，聪明地管理现有资源往往更有效。对普通用户来说，这意味着 AI 助手的「记性」问题不是无解的——通过外部存储和智能调度，即使模型本身窗口有限，也能实现长期陪伴。这也是理解后续所有记忆系统的基础框架。",
        "practice": "如果你在开发 AI 应用，MemGPT 的分层思路值得直接借鉴：把需要长期保留的信息放到外部存储，只在当前任务需要时检索进上下文。选择方案时，Letta（MemGPT 的产品化版本）提供了现成的记忆块和工具接口，可以快速上手。注意它的价值在于管理「什么时候记、什么时候忘」，而不是简单地把历史全塞进去。",
        "tags": ["智能体记忆", "上下文管理", "虚拟内存"],
    },
    {
        "id": "generative-agents-2304.03442",
        "title": "Generative Agents: Interactive Simulacra of Human Behavior",
        "source": "arXiv:2304.03442 · Stanford · UIST 2023",
        "authors": ["Joon Sung Park", "Joseph C. O'Brien", "Carrie J. Cai", "Michael S. Bernstein"],
        "published": "2023-04-07",
        "url": "https://arxiv.org/abs/2304.03442",
        "code": "https://github.com/joonspk-research/generative_agents",
        "scores": {"importance": 5, "practicality": 3, "readability": 4, "reproducibility": 5, "impact": 5, "timeliness": 3},
        "oneline": "给虚拟小镇的居民装上记忆流和反思机制，涌现出真实的社交行为",
        "background": "要让人工智能体表现得像人，光会说话远远不够，还得会记忆、会反思、会规划。斯坦福的研究者搭建了一个名为 Smallville 的虚拟小镇，放入 25 个 AI 居民，想看看它们能否像真人一样生活。挑战在于：如果智能体只能记住零散的观察，它就无法形成「我这个人是怎样的」「我和谁关系好」这类抽象认知，行为会很单薄。这项工作的目标就是让智能体拥有从日常经历中提炼高层认知的能力。",
        "method": "系统给每个智能体配了一条「记忆流」，把所有观察到的事以自然语言存下来，附带时间和重要性。检索时用一个三因子公式打分：新鲜度（越近越优先，指数衰减）、重要性（由模型给事件打 1-10 分）、相关性（与当前问题的语义相似度）。最关键的创新是「反思」机制：当近期事件的重要性累计超过阈值，智能体会停下来思考「这些经历说明我是怎样的人」，生成高层结论写回记忆，供以后反复使用。有了反思，智能体还能制定从粗到细的计划，并根据新观察随时调整。",
        "findings": [
            "在 25 个智能体、模拟两天的实验中，仅给出「办一场情人节派对」这一条种子指令，就涌现出信息传播、互相邀约、协调出席等复杂社会行为。",
            "消融实验表明，观察、规划、反思三个模块缺一不可，去掉反思后智能体的行为明显变得肤浅。",
            "局限也很明确：反思是粗粒度摘要而非因果结构，记忆流线性增长导致检索成本上升，评测依赖主观人类判断。"
        ],
        "takeaway": "这项工作说明真正像人的记忆不是录像式的完整记录，而是不断提炼、不断抽象的过程。我们记住的不是某年某月某天做了什么，而是「我是一个热爱研究的人」这样的结论。对AI助手设计来说，这正是从「存数据」走向「懂用户」的关键一步。",
        "practice": "如果你想让 AI 应用表现出个性，可以借鉴「反思」的思路：不要只存原始对话，而是定期让模型从历史中提炼用户画像和偏好摘要，再把这些摘要用于后续交互。检索时的三因子打分也很实用——单纯按语义相似度找记忆往往会漏掉重要但表述不同的内容。",
        "tags": ["智能体记忆", "记忆流", "反思机制"],
    },
    {
        "id": "mem0-2504.19413",
        "title": "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory",
        "source": "arXiv:2504.19413 · mem0.ai",
        "authors": ["Chhikara", "Khant", "Aryan", "Singh", "Yadav"],
        "published": "2025-04-29",
        "url": "https://arxiv.org/abs/2504.19413",
        "code": "https://github.com/mem0ai/mem0",
        "scores": {"importance": 4, "practicality": 5, "readability": 4, "reproducibility": 5, "impact": 4, "timeliness": 5},
        "oneline": "把记忆维护做成增删改查四种离散操作，大幅降低长期对话的成本和延迟",
        "background": "很多 AI 产品在演示时很惊艳，但一到真实场景就暴露问题：用户聊了三个月，助手要么忘了重要的事，要么把整个历史都塞给模型导致又慢又贵。Mem0 要解决的就是这个工程难题——如何在保持回答质量的同时，让长期记忆变得可扩展、可落地。它的定位不是发论文，而是做一个能直接用于生产环境的记忆层。",
        "method": "Mem0 的核心思想是把记忆维护做成一套离散操作。对话发生时，模型先抽取候选事实，与已有的相似记忆比对，然后决定执行四种操作之一：新增、更新、删除或什么都不做。这种设计让记忆库始终保持精简和最新。检索时融合语义、关键词和实体多种信号。它还有一个图结构变体 Mem0^g，把实体作为节点、关系作为边，遇到冲突时把过时关系标记为失效而非直接删除，保留历史可追溯性。",
        "findings": [
            "在 LOCOMO 基准上，相比 OpenAI 内置的记忆功能，LLM 裁判评分相对提升约 26%。",
            "相比把全部历史塞进上下文，p95 延迟降低约 91%，token 成本节省 90% 以上（约 1.8k 对 26k tokens）。",
            "需要注意口径：用 GPT-4o-mini 时全上下文得分反而更高，所以 Mem0 的主要优势在成本和延迟，而非绝对准确率。"
        ],
        "takeaway": "Mem0 最大的贡献是把模糊的记忆问题变成了清晰的工程问题——记忆不是一团混沌的数据，而是需要主动增删改查的资产。这提醒我们，设计长期记忆系统时，重点不是存得更多，而是维护得更干净。对开发者来说，这是目前最容易落地的记忆方案之一。",
        "practice": "如果你要快速给应用加上长期记忆，Mem0 是首选之一，开源版本可直接部署。但要自己补上冲突治理和审计能力——生产环境里「谁在什么时候改了哪条记忆」很重要。另外要理性看待宣传数字：它省成本、降延迟的效果是扎实的，但准确率提升要看具体对比对象。",
        "tags": ["记忆管理", "生产实践", "工程落地"],
    },
    {
        "id": "zep-2501.13956",
        "title": "Zep: A Temporal Knowledge Graph Architecture for Agent Memory",
        "source": "arXiv:2501.13956 · Zep AI",
        "authors": ["Preston Rasmussen", "Pavlo Paliychuk", "Travis Ryan", "Daniel Chalef"],
        "published": "2025-01-27",
        "url": "https://arxiv.org/abs/2501.13956",
        "code": "https://github.com/getzep/graphiti",
        "scores": {"importance": 4, "practicality": 4, "readability": 4, "reproducibility": 5, "impact": 4, "timeliness": 5},
        "oneline": "用双时态知识图谱记录事实的有效期，让 AI 回答「三个月前是什么样」",
        "background": "现实世界的信息是随时间变化的：某人的公司、住处、观点都会变。传统知识图谱默认一条事实永久有效，这导致 AI 无法正确处理「小明上周喜欢喝咖啡，但这周改喝茶了」这类问题。企业场景尤其需要这种时间维度的推理能力——既要知道现在的状态，也要能还原历史。Zep 就是为此设计的记忆层服务。",
        "method": "Zep 的核心引擎 Graphiti 构建了一个「双时态知识图谱」。它把记忆分成三层：原始事件层、实体事实层、社区摘要层。每条事实边带有四个时间戳，分别记录它在现实中何时有效、系统中何时创建和失效。当新事实与旧事实冲突时，系统不删除旧事实，而是把它的有效期截断——这样既能回答「现在是什么」，也能回答「三个月前是什么」。检索时混合使用向量相似度、关键词和图搜索，再重新排序。",
        "findings": [
            "在深度记忆检索基准上以 94.8% 略胜 MemGPT 的 93.4%。",
            "在更具挑战性的 LongMemEval 上，准确率从 60.2% 提升到 71.2%，同时把平均上下文从 11.5 万 token 压到 1.6k，延迟降低约 90%。",
            "论文也坦承短板：单会话助手的细节保留反而下降约 17.7%，构图阶段的模型调用成本较高。"
        ],
        "takeaway": "Zep 让我们看到，时间的维度对记忆有多重要。真正的记忆不是一堆静态事实，而是一条有起点和终点的时间线。这对需要审计、需要追溯的应用场景（客服、医疗、法务）尤其关键——你不仅要知道答案，还要能说清这个答案在哪个时间段成立。",
        "practice": "如果你的应用涉及用户状态随时间变化（偏好、职位、项目进度），双时态图是值得考虑的方案，Graphiti 开源可直接用。但要评估成本：构图阶段要调用模型抽取实体和关系。对于简单的偏好记忆，它可能过重；对于复杂的企业知识管理，它的价值才显现出来。",
        "tags": ["知识图谱", "时序推理", "长期记忆"],
    },
    {
        "id": "a-mem-2502.12110",
        "title": "A-MEM: Agentic Memory for LLM Agents",
        "source": "arXiv:2502.12110 · NeurIPS 2025",
        "authors": ["Wujiang Xu", "et al."],
        "published": "2025-02-17",
        "url": "https://arxiv.org/abs/2502.12110",
        "code": "https://github.com/WujiangXu/AgenticMemory",
        "scores": {"importance": 4, "practicality": 4, "readability": 4, "reproducibility": 5, "impact": 4, "timeliness": 5},
        "oneline": "借鉴卡片盒笔记法，让记忆自主建链接、随新经验持续演化",
        "background": "很多记忆系统的问题是「死板」：存储结构和操作规则都是人事先定好的，无法适应不同场景；记忆一旦存进去就不再更新，知识之间也没有关联。A-MEM 借鉴了人文领域广受推崇的卡片盒笔记法，想让 AI 的记忆像人的知识管理一样：原子化的记录、自由建立联系、随着新信息不断演化。",
        "method": "每条记忆被写成一张结构化的笔记卡，包含原始内容、时间戳、关键词、分类标签、语义描述和关联集合。新记忆到来时，系统先用向量相似度找到近邻，再让模型判断该不该建立双向链接。最独特的是「记忆演化」机制：新信息的加入会触发相邻旧记忆更新自己的语义描述和标签——知识网络因此是活的，会随经验生长。检索时先按相似度召回，再沿着链接扩展。",
        "findings": [
            "在 LoCoMo 长对话基准上，时序推理 F1 从 MemGPT 的 25.5% 提升到 45.9%，提升约 80%。",
            "单次记忆操作约消耗 1200 token，远低于对比方案的约 16900 token。",
            "局限：在对抗性类目上得分低于部分基线，不能简单宣称全面超越。"
        ],
        "takeaway": "A-MEM 揭示了一个重要方向：好的记忆系统应该像知识管理而非数据库。我们整理笔记时，新想法会让我们重新理解旧笔记——这种「越用越通透」的特性，正是当前 AI 记忆系统最缺乏的。把记忆当作可生长的网络，而不是静态的仓库，是这条路线最有价值的洞察。",
        "practice": "如果你的应用需要多跳推理或知识演化（比如研究助手、个人知识库），A-MEM 的思路很有参考价值。实现上可以分步走：先做结构化笔记卡和相似度检索，再加链接，最后才上演化机制——演化是最复杂也最容易出问题的部分，建议充分测试。",
        "tags": ["卡片盒笔记", "知识演化", "智能体记忆"],
    },
]


def main():
    data = storage.data_dir()
    # 读取或新建当日报告
    path = data / (DATE + ".json")
    report = storage.load_report(DATE) or {"date": DATE, "summary": "", "items": []}
    existing = {item["id"] for item in report["items"]}
    added = 0
    for paper in PAPERS:
        if paper["id"] in existing:
            continue
        scores = dict(paper["scores"])
        scores["total"] = sum(scores[d] for d in DIM)
        item = {
            "id": paper["id"],
            "type": "paper",
            "title": paper["title"],
            "source": paper["source"],
            "authors": paper["authors"],
            "published": paper["published"],
            "url": paper["url"],
            "code": paper["code"],
            "impact": scores["impact"],
            "scores": scores,
            "reading_time": 6,
            "oneline": paper["oneline"],
            "background": paper["background"],
            "method": paper["method"],
            "findings": paper["findings"],
            "takeaway": paper["takeaway"],
            "practice": paper["practice"],
            "tags": paper["tags"],
        }
        report["items"].append(item)
        added += 1
    report["summary"] = "专题补充：Agent 记忆机制经典工作精选 %d 篇（MemGPT / Generative Agents / Mem0 / Zep / A-MEM），系统呈现从虚拟上下文、记忆流反思到生产级记忆服务的演进脉络。" % len(report["items"])
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    index = storage.load_index()
    dates = index.get("dates", [])
    if DATE not in dates:
        dates.insert(0, DATE)
    index["dates"] = dates[:180]
    (data / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print("入库 %d 篇，当日共 %d 篇" % (added, len(report["items"])))


if __name__ == "__main__":
    main()
