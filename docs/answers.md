# 题目：面向材料研发的文献知识体与多Agent系统Demo

> 背景：我们是AI4Mat企业，招聘多Agent系统方向候选人。请你在一个受控范围内，完成一个“100篇材料研发文献→可查询、可溯源、可验证的知识体”的demo。我们重点考察你能否在真实约束下做系统设计，而不是只搭一个RAG聊天界面。

## 任务范围与数据约束

> 1. 选择一个明确的材料子领域（如某类合金、固态电解质、催化材料等），从公开可获取的文献中选择100篇，提交文献清单（DOI/arXiv ID/链接、标题、年份、类型、材料体系、是否含性能表格、抽取难度标注）。允许聚焦子领域，但须说明选择依据。
>
> 2. 不提交受版权保护的PDF全文，只提交文献ID/链接和必要的短引文片段。
>
> 3. 100篇采用分层处理：全部完成元数据和摘要级结构化；至少10篇完成“成分–工艺–结构–性能”关系抽取、验证和端到端查询演示；其余文献说明如何按同一流水线扩展。

### 回答 · 项目元数据与选型总览

| 决策项 | 本次选择 | 依据与边界 |
|---|---|---|
| 材料与工艺 | Ti-6Al-4V 钛合金，激光粉末床熔融（LPBF） | 固定合金和成形路线，研究热处理、组织与力学性能的关联 |
| 目标用户 | 材料专家、研发负责人、数据工程师 | 支持试验筛选、证据复核与数据入库 |
| 数据来源 | OpenAlex 发现候选，PMC 开放 JATS XML 回源 | 2014–2026 年，按 PMCID、DOI 去重，正文不随包分发 |
| 数据规模 | 100 篇摘要结构化，其中 10 篇深抽，25 个状态、64 条性能事实 | 90 篇仅作选文线索，禁止用摘要共现补全性能 |
| 指标与单位 | UTS、YS、UCS 用 MPa，EL 用 %，维氏硬度用 HV | 同一论文、同一状态关联多项测量，保留取向和原始误差 |
| 知识体 | SQLite 关系表实现逻辑图，JSON 保存证据 | 事务发布、版本隔离、外键约束，便于离线审计 |
| 协调与模型 | 默认由本地规则完成全流程。可选 GLM 调度、抽取、语义复核、差异仲裁和查询规划五个角色 | `rule` 纯规则，`llm` 在线调用，`replay` 离线回放。三种模式均由本地代码核对证据并控制写入 |
| 交付形式 | Python 3.10+ 命令行、本地 HTTP、原生 JS 与 SVG | 无第三方运行依赖，支持按证据查询与强塑性图 |
| 规则基线 | 独立回读原表、注入错值、15 题 BM25 Top-4 成对对照 | 拦截 1/1。知识体 3 胜、12 平、0 负，限开发集。模型结果见 [GLM 实验](glm.md) |

[1）专家需求与真实场景](#q1) · [2）知识体设计与功能控制点](#q2) · [3）数据处理与多Agent流水线](#q3) · [4）Demo与验证](#q4) · [5）复盘与团队协作](#q5) · [附录 100 篇清单](#catalog)

### 为什么选这个范围

选择激光粉末床熔融（LPBF，含文献常用的 SLM、L-PBF、PBF-LB 等表述）制备的 Ti-6Al-4V。此方向有同一合金不同热处理、同工艺不同取向和两种载荷模式，便于验证「同试样多指标」和「证据不足时拒答」。例如 [PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 的表 2 区分两个取向，[PMC5951421](https://pmc.ncbi.nlm.nih.gov/articles/PMC5951421/) 的表 2 同时列出 SLM 与 EBM。二者均不能直接按材料名称合并。摘要层允许涉及其他材料和工艺的对照研究，深度层仅收目标材料和工艺的原始组。

[清单 CSV](../data/catalog.csv) 使用 UTF-8 BOM，可用表格软件打开。100 个不同的 PMCID、DOI 和标题，电子出版年 2014–2026。研究论文 96 篇，数据论文与综述各 2 篇。清单中的「材料体系」指筛选目标，多材料对照见题名和原文。

### 发现和冻结

2026-12-17 通过 [OpenAlex Works](https://api.openalex.org/works) 查找题名或摘要包含指定词项、具 PMCID 和摘要的记录。检索式、过滤器和获取脚本见 [collect.py](../tools/collect.py)。

```text
(Ti6Al4V OR "Ti-6Al-4V") AND
(LPBF OR SLM OR "selective laser melting" OR "laser powder bed fusion"
 OR "selective laser melted" OR "L-PBF")
```

接口当次返回 313 条候选。读取前两页，每页 100 条，辅以按主题定向找到的 PMC 论文。只采集 [PMC 开放数据](https://registry.opendata.aws/pmc-oa/) 中可读取的 JATS XML，抓取失败的条目不用于补数。以 XML 中第一份英文研究摘要及著录项为准，优先使用 epub 年份，可能与期刊卷期年份不同。要求摘要足够长、同时命中材料与工艺、DOI 唯一。人工排除铝合金综述、仅电子束试验、口腔修复病例和部分改性体系。抽取工作聚焦有可定位原始数据的 10 篇，其余为公开可取的方便样本。样本偏向开放获取、英文和结构规则的期刊，不代表全部 LPBF 研究，也不适合据此统计行业工艺占比。

**以 [selection.txt](../data/selection.txt) 中的编号重建，避免搜索排序漂移。** [papers.json](../data/papers.json) 存逐篇 PMC 阅读链接、版本化 XML 链接、摘要哈希、词项和定位。抽取第一个 abstract 元素的全部文本节点、合并连续空白后，在 Unicode 字符串中使用前闭后开的偏移区间。相同概念只取首次提及。摘要层共 928 条词项锚点，包含 100 篇工艺、88 篇组织、86 篇性能、36 篇方法、29 篇数值量纲线索，各类可重叠。「未检出」表示现有规则未命中。指标与量纲只有在深度层核对之后才可联接。

**力学性能表**　[判定代码](../tools/tables.py) 检查 JATS 的表头、转置行名和题注，并要求表中有数值。范围包括强度、延伸率、硬度、模量、疲劳等，含对照组和综述中的性能表。只记录首个支持判定的表，未必是深抽所用的表。单纯工艺、孔隙率、粗糙度、残余应力、拟合误差、元素比例不计。本轮回看了未确认条目的表头和内容，5 项判定保存在 [TABLE_REVIEW](../tools/freeze.py)。最终 40 篇标「是」，60 篇标「否」。否仅指该范围内未检出，不包括外部补充材料或图中的数值。表格判定尚无双人盲标。

**难度**　题名或摘要出现脚本列出的混合材料或工艺信号、综述或表格待核为高。其余有力学性能表且摘要提及抗拉强度、屈服强度或硬度为低，剩余为中。高 10、中 70、低 20。此标签用于安排抽取顺序，不能解释为实测失败概率。

### 10 篇实验论文的试样边界

| 来源及性能位置 | 状态数 | 性能事实数 | 需要特别处理的边界 |
|---|---:|---:|---|
| [PMC8911846](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/) 表 3 | 4 | 12 | 同温度的水淬与后续时效分开 |
| [PMC8875346](https://pmc.ncbi.nlm.nih.gov/articles/PMC8875346/) 表 4 | 4 | 8 | 取本文实测组，剔除表 5 的他引值 |
| [PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 表 2 | 4 | 12 | AF、HLT 各保留 H 与 V，不混用均匀延伸率 |
| [PMC8509325](https://pmc.ncbi.nlm.nih.gov/articles/PMC8509325/) §3.5 正文 | 2 | 2 | 仅取抗压强度。牌号依据 §2.1 与图 4，§2.3 疑似笔误待核 |
| [PMC11433528](https://pmc.ncbi.nlm.nih.gov/articles/PMC11433528/) 表 6 | 2 | 6 | 按 Ti-6Al-4V 分组，排除 Ti-6Al-7Nb |
| [PMC6356939](https://pmc.ncbi.nlm.nih.gov/articles/PMC6356939/) 表 4 | 2 | 6 | 表中延伸率与 §3.2.1 断裂应变口径待核，暂不采集 EL |
| [PMC12787245](https://pmc.ncbi.nlm.nih.gov/articles/PMC12787245/) 表 9 | 3 | 6 | 仅 Rm 和 A。炉冷速度与试样数量有待核实 |
| [PMC5951421](https://pmc.ncbi.nlm.nih.gov/articles/PMC5951421/) 表 2 | 1 | 3 | 仅 SLM 组，排除 EBM 与综述表 |
| [PMC12347111](https://pmc.ncbi.nlm.nih.gov/articles/PMC12347111/) 图 5 对应正文 | 2 | 6 | 以 AT、HIP 组的文字概述为准，强度是约值，不能拆成方向实测值 |
| [PMC13363186](https://pmc.ncbi.nlm.nih.gov/articles/PMC13363186/) 图 10–11 对应正文 | 1 | 3 | 表 1 性能为常规工艺对照，目标组按正文取数 |

**数据边界**　7 篇从粉末表中提取了 Al、V，另 3 篇仅核实牌号。保留报告口径，不能把供应商规格当作成品检测值。23 条抗拉强度、15 条屈服强度、21 条延伸率、3 条硬度、2 条抗压强度合计 64 条，涉及 25 个状态。计算用中心值，文献中的「±」保留原貌。温度按原文保留 K 或 °C，不能把 K 静默当成 °C。

### 可选回源校核

在仓库根目录运行以下命令。第一步需要联网，缓存写入仓库旁的 `../multi_agent_material-local/.work/`。新机器仅需下载锁定的 100 篇。若有报错，先查缺失文件及上游版本，不要直接更新冻结清单。

```bash
python -B -X utf8 tools/collect.py frozen
python -B -X utf8 tools/verify_sources.py
python -B -X utf8 -m tools.freeze
```

末步比较规范 JSON 哈希和逐文件内容。仅在已复核并准备发新版时使用 `python -B -X utf8 -m tools.freeze --create`，该命令会重写冻结文件与 CSV。重新探索候选时可执行 `python -B -X utf8 tools/collect.py 1 2` 和 `python -B -X utf8 -m tools.freeze --list`。提交内容包含书目信息、链接、短词项、必要的证据摘录和结构化转录，未附 PDF、XML 或完整摘要。论文与数据按各自来源页的授权使用。

## 必须回答的五个问题（对应交付物）

<a id="q1"></a>

## 1）专家需求与真实场景

**原题**

> 写出至少5个具体使用场景。每个场景包括：用户角色（材料专家/研发负责人/数据工程师）、触发条件、输入、典型查询、期望输出、对研发决策的影响、失败代价。并说明：现有检索或朴素RAG为什么不够，知识体必须提供什么额外能力。

**回答**

以下问句可直接输入 Demo。**摘要层用于选文，试样层用于核对报告值。** 同一牌号下，每条结果都要能回到某篇论文中的某个试样状态。这里的「试样」可能是一组试件的汇总，不能据此推断单件合格率。下文的试验安排与决策建议由人作出。

关键词检索能找到相关论文，读者仍需逐行核对。Demo 中的朴素 RAG 也会过滤指标和条件，但只处理 BM25 排名前四的证据块。只要对照组未被召回，回答器就无法补齐它。知识体可先在全部已验证试样中筛选，再回读原始依据。以下各例说明需要控制的错误，具体胜负见成对评测。

### 1. 研发负责人筛选兼顾强度与塑性的热处理路线

项目只够安排一轮小批复验。负责人输入多步热处理、三态组织和两项筛选门槛，要求两个指标来自同一状态。

> 多步热处理后，哪些三态组织试样的 UTS ≥ 1080 MPa 且延伸率 ≥ 15%？

**预期结果**　沿 Ti-6Al-4V → 热处理 → 组织 → 取向对应的试样 → 两项性能查询。[PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 的 §2.2、图 5 和表 2 分别支持工艺、组织和数值。

| 试样 | 取向 | 抗拉强度 UTS（MPa） | 延伸率 EL（%） |
|---|---|---:|---:|
| HLT-H | 水平 | 1089 ± 8 | 18.5 ± 4.1 |
| HLT-V | 竖直 | 1092 ± 2 | 15.8 ± 2.8 |

**决策和代价**　两组按中心值入选。竖直组延伸率仅比门槛高 0.8 个百分点，应优先增加该方向的重复试验。若把竖直组强度与水平组延伸率拼成一行，团队可能把从未测得的组合写入目标书。

**检索缺口**　相邻表格行通常一起命中。知识体要按文献与试样标识关联两列，再做数值筛选，保留原始「±」表达。

### 2. 热处理工程师选择炉冷或水淬作为对照

试验单已锁定 850 °C 保温 2 h，冷却设备时段有限。工程师输入论文编号、温度、冷却方式和目标指标。

> PMC8911846 中 850 °C 炉冷和水淬的抗拉强度及延伸率分别是多少？

**预期结果**　[表 3 第 2、3 行及 §3.1.2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/) 中，炉冷 HT850FC 为 986 MPa、13%，以片层 α + β 为主。水淬 HT850WC 为 930 MPa、10.4%，可见 α″ 马氏体。两组均为室温拉伸，取向未核实。

**决策和代价**　先复验炉冷组，保留水淬组作组织对照。若混入同表 1020 °C 炉冷组的 14.5%，将按错误的温度窗口安排炉次。

**检索缺口**　仅按「炉冷」召回会同时命中多个温度。需要联合过滤温度与冷却方式，再从同一状态回到组织证据。保温时长须在工艺字段中核对。

### 3. 材料专家仲裁跨论文的原始态强度差异

两批文献数据准备合并为工艺基线。专家输入原始态、抗拉强度和跨文献差异筛查条件。

> 哪些原始态抗拉强度存在跨文献差异？

**预期结果**　[PMC11433528 表 6 的 S8](https://pmc.ncbi.nlm.nih.gov/articles/PMC11433528/) 报告 805 ± 38 MPa，[PMC12787245 表 9 的 S0-as-build](https://pmc.ncbi.nlm.nih.gov/articles/PMC12787245/) 报告 914 ± 5 MPa。两者标称参数均为 250 W、1200 mm/s、扫描间距 0.1 mm、层厚 0.03 mm。按较小中心值计算，差异为 109 / 805 ≈ 13.5%，标为「条件待核对」。

**决策和代价**　S8 的标距为 25 mm，取向待核。S0 沿成形方向，标距待核。先补齐条件再决定能否合并。直接求平均会掩盖取向或试验方法的差异，导致内部基线失真。

**检索缺口**　按相关性选一篇会丢掉另一侧证据。知识体应同时保存两条事实、差异计算依据和复核任务，避免让最新值覆盖历史值。

### 4. 试验工程师复核受压构件的候选工艺

评审表只写了「强度 1512 MPa」。工程师拿到原论文编号，需确认载荷类型和热处理前后的变化。

> PMC8509325 的抗压强度如何变化？

**预期结果**　[§2.5 与 §3.5 图 7 对应正文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8509325/) 给出原始态抗压强度 UCS 1512 MPa，1000 °C 保温 2 h 后为 1182 MPa。两者均为垂直成形方向压缩的五件均值。当前证据未核实测试温度与标准，牌号表述也需核对 §2.1、§2.3 和图 4。

**决策和代价**　将两组列入压缩复验清单，并核实牌号。若把 1512 MPa 填进拉伸性能表，后续会按错误的载荷指标筛掉其他路线。

**检索缺口**　两类强度都用 MPa。知识体必须区分 UCS 和 UTS，允许追溯到正文句子。追问「PMC8509325 的抗拉强度是多少？」应返回证据不足。

### 5. 数据工程师检查导入后的空值

批量导入时发现一条退火记录的屈服强度为空。工程师输入文献编号、温度和缺失字段，检查表头映射。

> PMC8875346 950 °C 退火的屈服强度是多少？

**预期结果**　返回证据不足。[表 4 第 4 行](https://pmc.ncbi.nlm.nih.gov/articles/PMC8875346/) 当前采集的指标为抗拉强度 1007 ± 3 MPa 和延伸率 14 ± 0.1%。可追问「PMC8875346 950 °C 退火的抗拉强度和延伸率是多少？」核对已入库的两列。

**决策和代价**　保留屈服强度空值，如项目需要则回源补查。将抗拉强度复制到屈服强度列会污染后续训练集。未命中也不能据此断言论文全文没有报告该值。

**检索缺口**　相近术语容易召回正确试样的错误列。必须核对指标、列头和原始单元格，缺少对应事实时允许拒答。

<a id="q2"></a>

## 2）知识体设计与功能控制点

**原题**

> 给出知识体最小schema：节点、边、属性、证据字段（来源文献、原文位置、抽取Agent版本、验证状态、置信度、版本号）。说明存储选型及理由。列出面向真实场景的功能清单，至少覆盖：多跳查询、跨文献冲突表示、证据溯源、权限与审计、版本化、人工复核入口。
>
> 给出关键控制点及指标，至少选择并定义6项：实体/关系抽取F1、证据溯源覆盖率、跨文献冲突检出率、错误写入拦截率、多跳查询成功率、知识体增强查询 vs 朴素RAG胜率、每篇Token成本、p95查询延迟、人工复核率。

**回答**

系统要回答的是「哪篇文章的哪一组试样，在什么条件下报告了什么值」。只有先锁定试样，才能把粉末成分、工艺、组织和性能连起来。组织表征可覆盖整组，拉伸值可细分为不同取向。连接表达实验中的关联，不推断因果。

### 逻辑图与物理表

```mermaid
flowchart LR
    D[文献] -->|摘要提及| T[概念与位置]
    D -->|报道| S[试样状态]
    D -->|提供| C[粉末成分]
    C -->|用于| S
    S -->|经历| P[成形与后处理]
    S -->|观察到| M[组织]
    S -->|测得| F[性能记录]
    F -->|依据| E[证据与测试条件]
    E -->|定位| D
    F <-->|待核对差异| G[另一篇的记录]
    F -->|属于| V[快照]
```

[可执行 DDL](../matkg/db.py) 保留了联接所需的主键和外键。当前用关系表实现逻辑图，工艺、组织与条件内嵌于试样行，成分是文献内针对目标粉末的对象。这一取舍利用了深度集每篇只取一种目标粉末的约束。若出现多批次，须先拆出 `powder_lot_id` 再扩展，不能让一篇文章的所有试样默认共享同一成分。

| 对象 | 键和属性 | 关联与约束 |
|---|---|---|
| runs | version、started、digest、agent_version、model、prompt、tokens、retries、injection | 一次构建一个快照。摘要和深度输入以规范 JSON 的 SHA-256 绑定 |
| papers | version、PMCID、DOI、record | 版本内 DOI 唯一。record 存标题、年份、类型、链接、牌号、表格依据、难度、摘要哈希和词项偏移 |
| composition | grade、Al、V、basis、location | 原料粉末的报告值，保留百分比口径。未采集的元素为 null，禁止用牌号名中的数字补值 |
| samples | version、sid、paper、sample、process、structure、condition、source | sid 由 PMCID 和原试样标识拼成，保留工艺顺序、形态、方向、速率、标准和未核实项 |
| facts | version、id、sid、metric、value、unit、raw、evidence、confidence、agent、status | 同一快照和试样每个指标至多一条。value 是筛选用中心值，raw 保留约值和离散量，status 仅允许 verified |
| conflicts | version、a、b、kind、reason | 两个同版本事实外键，记录差异方向以外的计算依据和条件缺口。原值并存 |
| events / reviews | seq、时间、版本、角色、文献、状态、消息和 payload。复核单含 id、触发事件、原因和状态 | 追踪候选、阻断、冲突、写入和人工操作。详情仅在命令行导出文件和数据库保留 |

**证据例子**　[PMC8911846](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/) 的 `HT850FC/UTS` 由表 3 正文第 2 行第 9 列支持。行中另有屈服强度和总延伸率。输入保留原表 ID、候选列序、试样标识和数值，性能证据另列实际表头。事实可经 paper 查 DOI 与链接，经 version 查快照哈希和流水线版本。规则抽取记为 `ExtractAgent@rules-1.1`，模型抽取记为 `GLMExtractAgent@实际模型名`。写入时统一从 0.97 起计分，条件明确写有「未核实」扣 0.07，数值含「≈」再扣 0.10。这是演示用的排查顺序，未作概率校准，也不衡量实验本身的质量。

**为何用 SQLite**　100 篇、25 个试样状态的查询以组合过滤、回读和同一试样内聚合为主。单文件事务能让文献、证据和日志同时发布，外键与唯一键可阻止孤儿事实。部署只需要 Python 标准库。当前 `knowledge` 视图先联接试样与性能，再在内存中筛选和分组。后续可把高频条件拆列并下推 SQL，按版本分区，接入全文索引。路径数量或并发写入成为瓶颈后再评估专门的图存储。

### 实际控制点

- **多跳查询**　查询规划器解析文献、试样、成分、工艺、组织、取向、指标、单位、比较符和极值。先在同一 sid 内配齐指标，再对每项作判断。温度匹配工艺中明确出现的摄氏温度，不能从保温温度推断拉伸温度。各指标共同约束时要求全部成立。
- **冲突表示**　仅在不同文献、工艺字符串一致、同指标同单位时计算 `abs(a-b)/min(a,b)`。超过 10% 则并列记录，只有条件全文一致且未标「未核实」才允许标为同条件冲突候选。规则基线有两条「条件待核对」边，来自同一对试样的 UTS 与 EL。模型仲裁还可标为「不可直接比较」。阈值对很小的延伸率敏感，不能据此判断统计显著性。禁止自动平均和按发表年覆盖。
- **可追溯与版本化**　数值可追到表格 ID、原列与行，或节号、段落和句序。旧版可按 `--version` 重放。读者只看整个事务提交后的快照。经核验仍与来源不符的候选整组隔离，输入哈希变化或构建事务中未捕获的异常会使本次构建失败，上一版仍可读。
- **权限与审计**　本地 Web 绑定 127.0.0.1，查询连接用 SQLite 只读模式，静态路由白名单，不能经 HTTP 复核或写入知识体。在线提问仅接受同源 JSON POST。CLI 的 reader 不能处理工单，reviewer 可带理由驳回或重开。该角色是调用方自报，只演示授权判断。审计事件记录写入、复核和模型评测。在线交互会把问题发给智谱，当前版本新增的交互日志仅记录哈希和调用元数据。旧记录可能含正文，参见[公开前检查](../README.md#github-公开前检查)。生产需接入身份系统、项目隔离、不可改写的审计存储与读访问记录。
- **人工复核**　从工单回到触发事件。数值错误查行列、原始单位和方向，条件不全时核对标距、载荷方式与样本数量。当前驳回与重开只改变工单。修订事实需要修改证据包、回源复核、再发布新版本，不提供跳过校验的批准按钮。

### 控制点和指标定义

| 控制点 | 分子、分母或计算方法 | 规则基线实测 |
|---|---|---|
| 摘要结构化覆盖 | 有合法摘要哈希、可定位词项和目标工艺标签的文献数 / 锁定清单数 | 100/100 |
| 溯源覆盖 | 有来源、定位、短证据、Agent、版号和验证状态的正式性能事实 / 全部正式性能事实 | 64/64。衡量字段完备，不保证语义正确 |
| 错误写入拦截 | 被拒签且写入失败、前后摘要一致的注入数 / 实际注入数 | 1/1。只有一个预设故障 |
| 多跳查询成功 | 完整集合和证据均正确的多跳题 / 多跳题 | 5/5 |
| 成对胜率 | 知识体独胜题 / 全部题，分母含平局 | 3/15，即 20% |
| 查询 p95 | 热连接、15 道题循环 7 次，按耗时排序取第 ⌈0.95×105⌉ 项，不含 HTTP、启动和渲染 | 5.268 ms。每次运行可变 |
| 每篇模型 Token | 构建阶段有用量记录的输入和输出 Token / 100，查询规划另计 | 0。model、prompt 为 null，模型重试 0 |
| 自然隔离率 | 隔离试样组数 / 已写入与已隔离的试样组数，排除故障注入 | 0/25。样本已整理，不能解释为自然错误率为零 |
| 人工复核触发率 | 涉及差异待核对的不同文献数 / 深度论文数，剔除故障演练 | 2/10。触发两条差异边，尚未获专家裁决 |

没有独立双人标注的实体和关系金标，暂不报告抽取 F1。差异候选也不等于真实冲突，检出率需由独立标注的可比冲突对作为分母。新增论文的最小实验见[复盘](#q5)。

<a id="q3"></a>

## 3）数据处理与多Agent流水线

**原题**

> 说明100篇文献如何解析、分块、抽取、验证、写入、版本化。多Agent设计是核心交付，不是可选项。至少定义3类Agent（如解析、抽取、验证、写入、查询规划），给出每类Agent的职责、工具白名单、输出schema、明确不能做什么、协调拓扑（黑板/Supervisor/流水线/混合）、共享状态机制、冲突仲裁规则和人工升级条件。必须论证：为什么需要多Agent而不是单Agent+工具链；估算多Agent带来的Token/延迟代价；设计至少一个失败注入场景（如抽取Agent产生格式正确但数值错误的三元组），展示系统如何拦截、记录并防止污染知识体。

**回答**

### 分层输入

1. **发现与筛选**　见本文开头的选文说明及[清单](#catalog)。仅在构建数据集时读取公开 JATS。按 PMCID、DOI 去重，使用稳定的 100 篇清单重放。PDF 不进入工程。
2. **摘要分块**　规范空白后保留每个概念的首次命中及 Unicode 区间。把牌号、LPBF 同义词、工艺、组织、性能、研究方法与量纲线索变成可筛选标签。命中 MPa 只说明出现过此量纲。摘要的共现不能升级为试样事实。
3. **深度分块**　以「文献＋状态」为边界。每块含来源定位、粉末、制备、组织、条件、短引文、规范列名和候选原值。表格连同组名和列头处理，正文按节和段落抽取。多材料列先核对分组，禁止把参考文献对照值当成本文测量。
4. **两条证据路径**　`part_*.json` 是人工选取和整理的试样证据包，包含中文归纳和逐列转录。另一条路径由 [verify_sources.py](../tools/verify_sources.py) 按表格选择器、正文模式独立读取原始值、单位、误差及短引文，在 `anchors.json` 冻结结果。两条路径共享试样定位规范，存在共同标注错误的风险。规则不能自动证明中文组织描述的语义。
5. **调度和发布**　[规则流程](../matkg/agents.py)与 [GLM 流程](../matkg/workflow.py)共用冻结输入，先检查哈希，再分派任务、隔离或写入候选、筛查跨论文差异。GLM 主管为全部文献排核查顺序，深抽范围仍取决于已有试样包。每次成功构建追加新快照，Web 和 CLI 查询同一视图。

### 角色、消息与边界

采用 Supervisor 协调的有向流水线，验证具有否决权，冲突筛查在候选通过后进行。共享状态由本轮只读来源映射、按 sid 投递的任务、SQLite 快照与追加事件构成。提取者拿到副本，验证者用回调独立回读原始块。本地角色共享进程，权限划分不提供操作系统级安全隔离。

**本地职责**　默认 `rule` 模式按下表独立完成全流程，无需外部模型。`llm` 与 `replay` 使用相同的本地解析、验证、写入和查询执行逻辑。

| 角色及决策 | 工具白名单 | 输出契约 | 明确禁止 |
|---|---|---|---|
| ParseAgent 识别摘要或深抽路径 | 摘要词典、位置检查、按试样分块 | document，jobs 为 `[(sid,source)]` | 不补缺失性能，不凭摘要共现写关系 |
| ExtractAgent 决定指标、单位和数值结构 | 标准列名解析器、数字解析器 | `{sid,pmc,sample,composition,process,structure,condition,evidence,claims:[{pos,metric,value,unit,raw}]}` | 无 DB 连接、无签名密钥，不修改证据或批准自身候选 |
| VerifyAgent 校验归属、列序与原值 | 来源回读、Decimal、白名单、范围规则、HMAC | `Verdict(reason,signature)`，拒绝时签名为空 | 不替作者改值，不把缺失值转为零，无写库工具 |
| WriteAgent 审核授权并持久化 | 本轮签名重算、参数化插入、数据库约束 | samples 和 facts 新行，失败抛出异常 | 不接收跨版本、过期或签后被修改的数据，不覆盖旧记录 |
| QueryAgent 选摘要、过滤、多跳、差异或拒答路径 | 只读视图、同试样联接、运算符白名单、证据渲染 | `{answer,steps,papers,facts}` | 不执行用户 SQL，不将候选当事实，不生成缺失数值 |
| 本地控制器协调与发布 | 输入哈希、调度、审计、复核队列、快照事务、差异筛查 | 版本号、事件、隔离单、冲突边 | 不绕过否决，不通过投票覆盖原表，不将异常版本发布 |

**五个 GLM 角色**　在线模式逐次调用模型。回放模式按角色、任务和请求内容匹配已记录的响应，重新执行本地检查。每个角色有独立提示和输出契约，只能看到本次提供的数据。可核对[调度代码](../matkg/workflow.py)、[抽取、复核和仲裁代码](../matkg/roles.py)及[查询规划代码](../matkg/planner.py)。

| 角色 | 允许读取的输入 | 输出与用途 | 权限限制 |
|---|---|---|---|
| Supervisor | 文献编号、标题、表格标记和摘要词项 | `queue` 按输入顺序给出优先级及核查重点，控制处理顺序并提示复核者 | 不能新增试样、跳过核验或发布快照 |
| GLMExtractAgent | 试样标识、证据定位、原表头和单元格、重试反馈 | `claims` 逐列返回 pos、metric、unit、value、raw，由本地补接试样上下文 | 看不到规则抽取答案，不能签名或写库 |
| SemanticVerifier | 试样上下文、核查重点、原表锚点和候选值 | 返回 decision 和 reason，选择 accept、retry 或 review | 不能改值，不能放行本地校验失败的候选 |
| ConflictArbiter | 本地筛出的两条已核验事实及试验条件 | 返回 decision 和 reason，选择 conflict、review 或 incomparable | 不删除、平均或覆盖任一侧，条件不足时本地将 conflict 降为 review |
| QueryPlanner | 用户问题和允许使用的词表 | 返回 mode 与 terms，将原问题片段映射到规范检索词，或声明超出范围 | 不能执行 SQL、改写阈值、指定其他快照或生成实测答案 |

**重试和人工升级**　模型候选先由 VerifyAgent 回读核验。列序或指标记法有误时，可按明确的列号排序或去除指标名中的重复单位，随后重新核验。原始值不作修补。核验通过后，SemanticVerifier 再检查归属和语义。格式错误、核验不符或收到 retry 时通常重抽一次。第二次仍未通过数值核验且单元格含 ± 时，额外允许一次逐列对齐的重读。收到 review 或用尽重试仍失败就隔离整组并建工单。只有本地核验通过且语义复核选择 accept，控制器才将候选交给 WriteAgent。已写入的事实若出现跨文献差异，则保留两端并发起复核。

写入和验证共享本轮随机生成的 HMAC 密钥，与智谱 API 凭据相互独立，签名绑定版本、候选、来源和独立锚点。该设计可防传递中的错配或误改，但无法对抗持有密钥或任意本机执行权限的代码。生产应将验证部署为独立签名服务，写入侧只验签。输入格式或定位损坏时停止构建。指标不一致、数值越界、YS 高于 UTS、单位或试样错误的候选均不能写入。

### 为什么分 Agent

对于固定且干净的少量表格，单进程脚本更简洁，也能实现相同计算。这里需要分配的是**提议权、核验证据的权力和发布权**。若同一生成者依赖自己写出的摘要来判断正确性，换单位或抄错相邻单元格的错误可能一直传到答案。独立回读、逐步审计和无签名拒写使定位错误与重放更容易。模型角色分开调用，可以让复核者回看原始锚点并要求重抽，让仲裁者专注试验条件的可比性。各角色可能使用同一底层模型，错误仍会相关。单 Agent 加独立的不可绕过验证器同样可行，现有实验没有证明增加角色必然提高正确率。

**成本**　纯规则模式不调用模型，耗时见 [events.jsonl](../reports/events.jsonl) 末行，计时不含下载、人工整理、数据库最终提交和评测。在线构建与查询规划分开统计。已报告的 Token、用量缺失、模型切换、请求耗时和重试可对照 [GLM 实验说明](glm.md)、[逐次调用](../reports/glm-calls.jsonl)和[评测汇总](../reports/glm-evaluation.json)。回放不新增模型 Token。单次请求的重试与业务流程要求的重新抽取分开核对。

**预算示例**　假设一个试样抽取输入 1,800、输出 400 Token，语义复核输入 1,200、输出 150 Token，两步合计 3,550 Token，比单独抽取的 2,200 增加约 61%。假设复核首字 0.5 秒、生成 50 Token/s，串行约增加 3.5 秒。此估算不含调度、仲裁和重试开销，尚未用单 Agent 对照实验测量净延迟差。

### 实际故障与升级

见[规则基线拦截记录](../reports/checks.json)首条。控制器复制 HT850FC 候选，把 UTS 的中心值和报告字符串同时从 986 改为 1086，保留 MPa 与其他列。这一值仍在筛查范围内且高于 YS。验证者在独立原表锚点发现差异，拒签。写入者实际收到坏候选并拒绝落库，主管保存前后事实摘要和工单。随后真实候选照常通过。测试还逐条比较规则模式下注入与未注入两份快照，剔除版本号后内容相等。模型调度可能改变注入试样，具体对象、拦截和差异记录见 [GLM 检查报告](../reports/glm-checks.json)。

### 怎样扩展到其余 90 篇

先按表格判定、题名和方法选出有原始测量的论文。补充 `tools/composition.py` 的粉末定位与 `tools/verify_sources.py` 的试样、表头或正文定位，按已有输入格式新增样本。按材料分组、测试方向、批次、热处理拆行后重跑冻结、校验和评测。没有可复核数据的文章仍留在摘要层。综述只建引用边，图中取点、无法还原的合并单元格和术语不明的指标转人工。后续收集足够多的新表后再把重复定位模式泛化为表头树、脚注和跨页合并解析器。首轮验收采用[两周盲测计划](#q5)，避免把十篇定制规则误当作任意文献抽取器。

<a id="q4"></a>

## 4）Demo与验证

**原题**

> 提交可运行demo（脚本/Notebook/容器均可），README说明环境、运行命令、样例输入输出和日志。demo需展示：至少3类Agent协作、至少10篇文献端到端运行、5个具体查询例子（含一个多跳查询）、一次故障注入及拦截记录、与朴素RAG的成对比较（至少10条查询，说明胜负或平局及理由）。允许使用公开模型API，但必须记录模型版本、prompt、Token消耗和失败重试；不得虚构运行结果。使用现成框架需说明框架边界和自研部分。

**回答**

### 环境与运行入口

[运行入口](../demo.py) 使用 Python 标准库的命令行、HTTP 和 SQLite 接口，浏览器使用原生 JavaScript 与 SVG。没有引入第三方 Agent 框架。任务分派、来源回读、验证签名、版本管理、查询规划、BM25 排序、评测与可视化均在本仓库实现。

在仓库根目录或提交包解压目录运行。需要 **Python 3.10 或更新版本**，已在 Windows Python 3.13.1 验证。Windows 上若没有 `python` 命令，可改用 `py -3`。

```bash
python -B -X utf8 demo.py serve
```

打开 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)。以上命令默认使用规则查询。数据库为空时自动按规则建库并评测，已有快照时读取最近完成的一版。端口占用时加 `--port 8766`，退出按 Ctrl+C。打开论文外链、可选回源和智谱实测需要联网。直接双击 HTML 无法提供查询接口。

### 复现五个 GLM 角色的协作

**离线回放**　使用单独的数据库回放[已记录的模型请求与响应](../reports/glm-calls.jsonl)。首次打开空库时，`serve --mode replay` 会重跑本地核验、写入和评测。已有快照时，`serve` 和 `query` 的 `--mode` 只选择查询方式，构建新快照请执行 `run`。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/replay.sqlite run --mode replay
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/replay.sqlite query "PMC10648098 AF-V 的 yield strength 是多少？" --mode replay
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/replay.sqlite serve --mode replay
```

**在线运行**　使用 `python -B -X utf8 demo.py run --mode llm` 构建，随后用 `python -B -X utf8 demo.py serve --mode llm` 在线提问。每次启动在线进程都要求通过终端手动输入一次密钥，关闭回显，忽略环境变量和配置文件。构建会发送公开的文献元数据、摘要词项、选定证据、候选和评测题。在线交互会发送提交的问题和词表。请勿提交保密材料。主模型为 `glm-4.7-flash`，服务繁忙时按[客户端策略](../matkg/glm.py)在同一智谱接口上尝试 `glm-4-flash-250414` 和 `glm-4.6v-flash`。

**核对结果**　按 [GLM 实验说明](glm.md)查看[逐题结果和用量](../reports/glm-evaluation.json)，再到[故障、隔离和差异记录](../reports/glm-checks.json)核对试样与证据。查询路径区分 GLM 规划、规则回退和保守拒答。模型计划不可用或回放缺少匹配请求时，只有本地能完整识别条件才会回退，否则拒答。评测按路径分列，混合流程得分不能直接解释为模型独立答对率。

### 规则基线的现场演示顺序

1. **查询**　首题返回 [PMC10648098 表 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 中 HLT-H 和 HLT-V 两个取向。展开查询路径，点击性能行，检查原始报告值和表头。
2. **强塑性图**　21 个点来自 8 篇论文。筛选 PMC10648098，比较 AF-V 与 HLT-V。图横轴为延伸率、纵轴为抗拉强度，点选后显示原文离散量。图上的中心值不能替代试验公差或设计许用值。
3. **文献库**　按题名、DOI、年份、性能表格或难度检索。点开摘要层文章，查看词项位置及缺失值。再打开深度层文章，对照同文不同试样。
4. **流水线**　筛选 `blocked`，查看 [PMC8911846](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/) 的 1086 MPa 错值如何被表 3 原值 986 MPa 拦截。筛选 `conflict`，比较标称打印参数相同、取向信息不全的两篇论文。前者不能入库，后者保留两边证据。
5. **对照评测**　展开第 9、10、12 题，查看局部最大值与全局最大值、部分召回与完整集合的区别。将「950 °C 退火的屈服强度」示例再问一遍，确认系统会在缺证据时拒答。

### 命令行、测试和复核

```bash
python -B -X utf8 demo.py run
python -B -X utf8 demo.py query "PMC8911846 中 850 °C 炉冷和水淬的抗拉强度分别是多少？"
python -B -X utf8 demo.py query "PMC10648098 AF-V 的屈服强度是多少？" --version 1
python -B -X utf8 demo.py run --no-inject
python -B -X utf8 -m unittest discover -v
```

`run` 每次构建新版本，默认包含故障演练。默认数据库在 `../multi_agent_material-local/build/knowledge.sqlite`，规则、在线、回放的报告目录分别为 `../multi_agent_material-local/build/v版本号/`、`../multi_agent_material-local/build/llm-v版本号/`、`../multi_agent_material-local/build/replay-v版本号/`。可在子命令之前用 `--db 路径` 指定独立数据库，或在 `run` 之后用 `--out 目录` 指定报告位置。若目标目录已有模型请求记录，换用新输出目录，在线续跑可加 `--resume 已有调用记录路径`。运行中的服务固定在启动时选定的快照，构建新版后重启服务或使用 `serve --version 版本号`。自动化用例使用临时目录或内存库，模型测试可用模拟客户端，接口测试只访问本机随机端口。

复核示例以首次构建的工单 1 为例。实际编号见流水线。驳回和重开会写审计事件，不能修改事实。

```bash
python -B -X utf8 demo.py review --id 1 --decision reject --note "原表为 986 MPa，驳回注入值" --actor reviewer
python -B -X utf8 demo.py review --id 1 --decision reopen --note "重新检查证据定位" --actor reviewer
```

### 规则基线的样例输入与实际输出节选

| 直接输入 | 答案节选 |
|---|---|
| 多步热处理后，哪些三态组织试样的 UTS ≥ 1080 MPa 且延伸率 ≥ 15%？ | HLT-H 为 1089 ± 8 MPa、18.5 ± 4.1%。HLT-V 为 1092 ± 2 MPa、15.8 ± 2.8% |
| 粉末 Al ≥ 6.5% 且含三态组织的水平试样，室温抗拉强度是多少？ | PMC10648098 / HLT-H，1089 ± 8 MPa |
| PMC8911846 中 850 °C 炉冷和水淬的抗拉强度分别是多少？ | HT850FC 为 986 MPa，HT850WC 为 930 MPa |
| PMC8509325 的抗压强度如何变化？ | 原始态 1512 MPa，1000 °C 处理后 1182 MPa |
| PMC6356939 去应力后的硬度是多少？ | 390 ± 18 HV |
| 哪些原始态抗拉强度存在跨文献差异？ | S8 与 S0-as-build 相差约 13.5%，条件待核对 |
| 哪些文献摘要同时提到疲劳和热处理？ | 5 篇，只表示摘要共现 |
| PMC8875346 950 °C 退火的屈服强度是多少？ | 当前证据不足，无法回答 |

[完整示例输出](../reports/examples.json) 包含 steps、papers 和 facts。规则查询支持 PMCID、已知试样、摄氏处理温度、部分组织与取向词、Al/V 百分比、UTS、YS、EL、UCS、硬度及阈值。自由表述中的陌生约束可能被规则忽略，回答前应核对试样与证据。GLM 查询规划可识别同义表述，数值、单位、文献号和试样仍从原问题解析。摘要检索请在问题里写「摘要」。文献库支持按 DOI 检索。

### 早期独立实验 · 单行 GLM 探针

[早期 GLM 单行记录](../reports/glm-probe.json)只涉及 PMC8911846 表 3 中 HT850FC 一行。当时仅用 GLMExtractAgent 替换规则抽取器，验证、写入和查询仍用本地代码，结果写入内存库。下表保留该次运行原始数据，单独统计，不计入五角色实验或下方规则基线。

| 项目 | 日志记录 |
|---|---|
| 请求及返回模型 | glm-4.7-flash |
| 生成设置 | temperature 0.1，最多输出 400 Token，关闭思考，返回 JSON 对象 |
| 调用量 | 输入 169 Token，输出 135 Token，合计 304 Token，重试 0 次 |
| 结果 | HTTP 200，通过验证。YS 932 MPa、UTS 986 MPa、EL 13% |

以下为该次请求的完整提示和输入。当前[探针程序](../matkg/glm_probe.py)已与五角色流程共用抽取提示、智谱客户端和主备模型策略。手动运行 `python -B -X utf8 -m matkg.glm_probe` 会使用智谱密钥并发送该行数据，默认生成 `../multi_agent_material-local/build/glm-probe.json` 和 `../multi_agent_material-local/build/probe-calls.jsonl`。指定 `--model` 后只测试指定模型，结果改存 `../multi_agent_material-local/build/模型名/`。重跑的提示、返回模型和用量可能与历史记录不同。离线演示无需执行此步骤。

```json
[
  {
    "role": "system",
    "content": "从以下材料论文表格行抽取所有性能。只返回 JSON 对象，键 claims 为按原顺序的数组。每项必须含 metric (YS、UTS 或 EL，T.E 表示延伸率 EL)、unit (MPa 或 %)、value (数值)、raw (原单元格字符串，不加单位)、pos (从0起的整数列序)。"
  },
  {
    "role": "user",
    "content": "{\"cells\":[\"932\",\"986\",\"13\"],\"headers\":[\"YS/MPa\",\"UTS/MPa\",\"T.E%\"],\"sample\":\"PMC8911846/HT850FC\"}"
  }
]
```

### 纯规则模式的离线成对实验

复现命令为 `python -B -X utf8 demo.py run`。以下为本次 Windows、Python 3.13.1、SQLite 3.45.3 的 [实际运行记录](../reports/evaluation.json)。这是人工构建的开发集，包含 4 道定位、3 道条件比较、5 道多跳、3 道证据不足题。开发者看过题目和数据，不能据此推断新论文上的泛化率。题目和目标集合在 [cases.json](../data/cases.json)，查询模块不读取答案。

### 对照与判分

- **共同输入**　同一版本的 100 个摘要概念块与 25 个试样证据块。两个系统均使用规则解析问题、相同的中英指标词典和显式 PMCID 过滤。共同的回答器执行试样内约束和极值运算，输出原值、单位、文献、试样与证据位置。均未使用外部模型。
- **朴素抽取式 RAG**　按中文双字、英文词项和数字切词。使用 BM25（k1 = 1.2、b = 0.75）取前 4 块，按表头填槽，由模板生成答案。摘要命中只供发现论文。基线可读取与知识体相同的结构化试样输入，不读取 facts、差异边和金标。文献编号过滤和指标同义词规范化用于避免人为削弱基线。
- **知识体**　从当前版本全部已验证事实出发，按试样键联接成分、工艺、组织与多项性能后筛选。检索预算不同是这里刻意测量的设计差异。后台可以扫描整张视图，不能把结果直接外推到大规模数据库。
- **判分**　精确匹配完整的「PMCID / 试样 / 指标 → 原始报告值」集合，逐项核对单位、数值、离散量、约值符号及来源位置。当前[判分代码](../matkg/benchmark.py)从冻结的原表锚点读取原值，按试样证据包核对定位，独立 XML 回读在冻结阶段完成。参考集合为空时，系统必须没有返回实测事实。全对计 1，其余 0。单侧得 1 则该侧胜，同分平局。该判分法不评估自然语言表达质量或拒答理由的充分性。

### 成对比较

| 题 | 筛选条件 | 参考答案或关键值 | 结果与原因 |
|---:|---|---|---|
| 1 | HT850FC 抗拉强度 | 986 MPa | 平。双方定位到表 3 同一行 |
| 2 | AF-V 屈服强度 | 1400 ± 8 MPa | 平。均保留 V 取向 |
| 3 | 去应力后硬度 | 390 ± 18 HV | 平。均选中去应力行 |
| 4 | HIP 后延伸率 | 16.3% | 平。均命中正文报告值 |
| 5 | 850 °C 炉冷和水淬 | 986、930 MPa | 平。两条均召回 |
| 6 | 压缩前后对照 | 原始态 1512、热处理 1182 MPa | 平。均按 UCS 返回 |
| 7 | PMC8875346 延伸率最高值 | 950 °C 组 14 ± 0.1% | 平。最高值在召回窗口内 |
| 8 | 多步热处理、三态组织、双阈值 | HLT-H、HLT-V 各两项 | 平。两个状态均召回并满足阈值 |
| 9 | 原始态含马氏体的最高 YS | AF-V，1400 ± 8 MPa | 知识体胜。基线只找到 AF-H 的 1265 ± 5 MPa 作为局部最大值 |
| 10 | UTS ≥ 1100 MPa 且 EL ≥ 7% | AF-H、SLM-printed、As-printed | 知识体胜。前四块集中于一篇，基线漏两组、四个值 |
| 11 | 片层、炉冷且 UTS < 900 MPa | S4-1000、HT1020FC | 平。均匹配两篇来源 |
| 12 | 原始态且 UTS < 950 MPa | S5、S8、S0-as-build | 知识体胜。基线只找到 S0-as-build |
| 13 | 950 °C 退火的 YS | 对应行未采集 | 平。均未将 UTS 当作 YS |
| 14 | 压缩论文的抗拉强度 | 证据不足 | 平。均拒绝跨载荷迁移 |
| 15 | PMC8911846 疲劳寿命 | 超出支持范围 | 平。共同规划器拒答，这题无法区分检索器 |

**结果**　知识体 15/15，基线 12/15。知识体 3 胜、0 负、12 平，净胜来自全局极值和跨论文全集查询。完整逐题问题、双方输出、引用、召回块和错误原因见 [evaluation.json](../reports/evaluation.json)。

**检索窗口敏感性**　同一基线分别取前 1、4、8 和全部 125 块，实测答对 5、12、13、15 题。全量读取时差距消失。这里能说明有限召回对精确集合查询的影响，无法证明知识体在所有问答任务上优于大模型或所有 RAG 实现。复核时应单独观察召回缺失、错误关联与拒答。

### 可复查的时间与故障

- [事件流](../reports/events.jsonl) 记录 179 个事件。末行给出本次总耗时 98.314 ms，含快照输入校验、调度和故障演练，计时截止数据库提交前。解析 28.849 ms、抽取 1.605 ms、常规验证 5.786 ms、写入 6.970 ms、跨篇筛查 5.111 ms。阶段数之和不含输入加载、日志和注入开销。
- [拦截日志](../reports/checks.json) 中，注入的 1086 MPa 被拒，原值 986 MPa 可正常查询。故障前后已接受事实的 SHA-256 均为 `7789c4a1727506b886d7b907124d3ddf550538c00d9fbd701e346ac9b8ffe5aa`。哈希只覆盖当前版本的事实投影，事件和工单会按预期增加。
- [自动化测试](../tests/test_demo.py) 在隔离数据库中对比正常快照和故障快照，覆盖源证据篡改、单位错误、签后内容变更、版本重放、权限和事务回滚。[接口测试](../tests/test_interface.py) 仅访问本机随机端口，校验资源、API、输入限制和只读行为。

<a id="q5"></a>

## 5）复盘与团队协作

**原题**

> 复盘：如果由一群领域专家共同推进，哪些决策需要明确？哪些接口/标准最容易扯皮？你的方案中哪些是临时假设？如果给你两周真实开发时间，你会先验证哪个假设、做什么最小实验？列出3个最大风险及缓解措施。

**回答**

### 先统一哪些决定

| 容易产生分歧的接口 | 本次约定与局限 | 负责拍板的人与交付依据 |
|---|---|---|
| 材料与工艺命名 | 以 Ti-6Al-4V 为入口。保留原文牌号、粉末信息和热处理顺序。检索同族牌号不意味着可以合并不同批次或 ELI 数据 | 冶金专家维护牌号映射和合并禁例，工艺工程师确认每步气氛、时长、冷却方式 |
| 试样与组织的对应 | 论文内的组级显微证据可供同组不同取向引用。不能声称每根拉伸棒均做过显微表征 | 材料专家给出组与试样的对应表。无法判定归属的记录转复核 |
| 指标、单位与统计量 | EL 暂作检索统称。总延伸率、均匀延伸率和不同标距的数据须看原列名。「±」含义未核实前不解读为置信区间 | 测试负责人制定字段字典，列明定义、方向、标距、标准、重复数和缺失原因 |
| 冲突、纠错与发版 | 当前按工艺文本完全一致、同指标同单位且中心值差异超过 10% 产生线索。文字差异会漏检，阈值仅用于分流 | 专家裁决可比性，研发负责人确定各指标容差，数据工程师保存依据并发新版本。现有复核入口仅支持驳回和重开 |

### 两周内先验证试样归属

**最值得先检验的假设**是面对新论文，两名专家能否独立地把制备步骤、组级组织图和性能表行归到同一状态，并让系统复用这种对应关系。当前深层证据包包含人工整理的工艺、组织和定位。单元格校验通过，仍可能整组关联错误。

| 工作日 | 最小实验 | 交付物 |
|---|---|---|
| 1–2 | 从未深抽的论文中另选 20 篇，覆盖常规表、多级表头、多取向和正文报告值。用 5 篇讨论分歧并冻结规则 | 试样标识规范、证据模板、不可判定示例 |
| 3–5 | 其余 15 篇由两位专家独立标注，彼此不可见且不看系统输出。第三人裁决分歧并保留未决项 | 盲测参考集和分歧清单 |
| 6–8 | 工程组仅使用原文和冻结规范生成候选关联，记录人工介入时间。另做对照，故意交换相邻行和取向标签，同时保持数值合法 | 每条关联的通过、隔离、漏提记录及复核工时 |
| 9–10 | 在同一批候选上比较仅校验单元格与增加试样归属校验两种设置。按表格类型复盘错误 | 逐篇错误清单、是否扩大自动写入范围的决定 |

用「文献、状态、取向、工艺、组织出处、指标、数值、单位、性能出处」整组匹配计分。分别报告正确写入数占写入数、正确写入数占可判定参考数，以及每篇复核分钟数，防止靠全部拒答取得好看的结果。**建议试点门槛**为盲测中无跨试样误写，且可判定参考记录至少覆盖 80%。达不到时只生成待审候选。小样本通过后也只扩大一轮抽检。上述计划和门槛均待验证。

### 最大的三个风险

1. **数值正确，试样错配。** 多级表头、取向后缀或组级图片容易造成整行错接。保留原表头路径与行标，做换行、换方向测试，归属不明时隔离整组。
2. **相同单位掩盖不同试验口径。** 把方向、标距、试验方法和统计定义做成可比性检查项。缺项时仅并列展示，禁止自动合并，交由测试专家判断。
3. **精选证据高估扩展能力。** 人工整理的样例可能偏向易读表格。按难度分层抽取未见论文，单列图示数据、无法判读和缺失条件，持续记录漏提率与人工分钟数，再决定优先开发哪类解析器。


<a id="catalog"></a>

## 附录　100 篇文献清单

编号 1–10 为深度样本，11–100 为摘要层样本。点击 PMCID 可读公开原文。表格列按本文开头的力学性能口径判定，逐篇依据和摘要标签见 [CSV](../data/catalog.csv)。

| 序号 | PMCID / 链接 | DOI | 标题 | 年份 | 类型 | 材料体系 | 含力学性能表 | 抽取难度 |
|---:|---|---|---|---:|---|---|---|---|
| 1 | [PMC8911846](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/) | 10.3390/ma15051978 | Effects of Annealing and Solution Treatments on the Microstructure and Mechanical Properties of Ti6Al4V Manufactured by Selective Laser Melting | 2022 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 2 | [PMC8875346](https://pmc.ncbi.nlm.nih.gov/articles/PMC8875346/) | 10.3390/mi13020331 | Densification, Tailored Microstructure, and Mechanical Properties of Selective Laser Melted Ti–6Al–4V Alloy via Annealing Heat Treatment | 2022 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 3 | [PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) | 10.3390/ma16216947 | Achieving an Excellent Strength and Ductility Balance in Additive Manufactured Ti-6Al-4V Alloy through Multi-Step High-to-Low-Temperature Heat Treatment | 2023 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 4 | [PMC8509325](https://pmc.ncbi.nlm.nih.gov/articles/PMC8509325/) | 10.3390/ma14195524 | Microstructural Tailoring and Enhancement in Compressive Properties of Additive Manufactured Ti-6Al-4V Alloy through Heat Treatment | 2021 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 5 | [PMC11433528](https://pmc.ncbi.nlm.nih.gov/articles/PMC11433528/) | 10.3390/ma17184604 | Microstructure and Mechanical Properties of As-Built Ti-6Al-4V and Ti-6Al-7Nb Alloys Produced by Selective Laser Melting Technology | 2024 | 研究论文 | Ti-6Al-4V | 是 | 高 |
| 6 | [PMC6356939](https://pmc.ncbi.nlm.nih.gov/articles/PMC6356939/) | 10.3390/ma12020321 | The Martensitic Transformation and Mechanical Properties of Ti6Al4V Prepared via Selective Laser Melting | 2019 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 7 | [PMC12787245](https://pmc.ncbi.nlm.nih.gov/articles/PMC12787245/) | 10.3390/ma19010080 | Evolution of the Metallographic Structure of Additively Manufactured Ti-6Al-4V and Ti-6Al-7Nb Titanium Alloys | 2025 | 研究论文 | Ti-6Al-4V | 是 | 高 |
| 8 | [PMC5951421](https://pmc.ncbi.nlm.nih.gov/articles/PMC5951421/) | 10.3390/ma11040537 | Influence of Inherent Surface and Internal Defects on Mechanical Properties of Additively Manufactured Ti6Al4V Alloy: Comparison between Selective Laser Melting and Electron Beam Melting | 2018 | 研究论文 | Ti-6Al-4V | 是 | 高 |
| 9 | [PMC12347111](https://pmc.ncbi.nlm.nih.gov/articles/PMC12347111/) | 10.3390/ma18153475 | Mechanical Properties and Fatigue Life Estimation of Selective-Laser-Manufactured Ti6Al4V Alloys in a Comparison Between Annealing Treatment and Hot Isostatic Pressing | 2025 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 10 | [PMC13363186](https://pmc.ncbi.nlm.nih.gov/articles/PMC13363186/) | 10.3390/ma19132888 | Characterization of Powder Bed Fusion–Laser Beam Ti6Al4V Samples in the As-Built and Stress-Relief States | 2026 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 11 | [PMC6678663](https://pmc.ncbi.nlm.nih.gov/articles/PMC6678663/) | 10.3390/ma12142331 | Effect of Laser Energy Density, Internal Porosity and Heat Treatment on Mechanical Behavior of Biomedical Ti6Al4V Alloy Obtained with DMLS Technology | 2019 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 12 | [PMC5793644](https://pmc.ncbi.nlm.nih.gov/articles/PMC5793644/) | 10.3390/ma11010146 | Selective Laser Melting Produced Ti-6Al-4V: Post-Process Heat Treatments to Achieve Superior Tensile Properties | 2018 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 13 | [PMC8432494](https://pmc.ncbi.nlm.nih.gov/articles/PMC8432494/) | 10.3390/ma14174804 | Wetting and Spreading of AgCuTi on Selective Laser-Melted Ti-6Al-4V | 2021 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 14 | [PMC12387259](https://pmc.ncbi.nlm.nih.gov/articles/PMC12387259/) | 10.3390/ma18163756 | Effect of Geometry on Local Microstructure in Ti-6Al-4V Fabricated by Laser Powder Bed Fusion | 2025 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 15 | [PMC5506958](https://pmc.ncbi.nlm.nih.gov/articles/PMC5506958/) | 10.3390/ma10040348 | An Assessment of Subsurface Residual Stress Analysis in SLM Ti-6Al-4V | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 16 | [PMC12706043](https://pmc.ncbi.nlm.nih.gov/articles/PMC12706043/) | 10.1038/s41598-025-27513-9 | Effect of process parameters on surface integrity in laser powder bed fusion of Ti-6Al-4V alloy | 2025 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 17 | [PMC6982097](https://pmc.ncbi.nlm.nih.gov/articles/PMC6982097/) | 10.3390/ma13010117 | The Effects of Feature Sizes in Selectively Laser Melted Ti-6Al-4V Parts on the Validity of Optimised Process Parameters | 2019 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 18 | [PMC9025229](https://pmc.ncbi.nlm.nih.gov/articles/PMC9025229/) | 10.3390/ma15082850 | A Numerical Study on the Mesoscopic Characteristics of Ti-6Al-4V by Selective Laser Melting | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 19 | [PMC9369844](https://pmc.ncbi.nlm.nih.gov/articles/PMC9369844/) | 10.3390/ma15155298 | Optimized XGBoost Model with Small Dataset for Predicting Relative Density of Ti-6Al-4V Parts Manufactured by Selective Laser Melting | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 20 | [PMC12370976](https://pmc.ncbi.nlm.nih.gov/articles/PMC12370976/) | 10.1038/s41598-025-16282-0 | Microstructure and corrosion resistance of hybrid additively manufactured Ti-6Al-4V via laser powder bed fusion | 2025 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 21 | [PMC8516886](https://pmc.ncbi.nlm.nih.gov/articles/PMC8516886/) | 10.1038/s41598-021-99959-6 | Impact of surface and pore characteristics on fatigue life of laser powder bed fusion Ti–6Al–4V alloy described by neural network models | 2021 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 22 | [PMC7436019](https://pmc.ncbi.nlm.nih.gov/articles/PMC7436019/) | 10.3390/ma13153348 | Pandora’s Box–Influence of Contour Parameters on Roughness and Subsurface Residual Stresses in Laser Powder Bed Fusion of Ti-6Al-4V | 2020 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 23 | [PMC6911884](https://pmc.ncbi.nlm.nih.gov/articles/PMC6911884/) | 10.1016/j.heliyon.2019.e02813 | The effect of oxygen pickup during selective laser melting on the microstructure and mechanical properties of Ti–6Al–4V lattices | 2019 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 24 | [PMC6073386](https://pmc.ncbi.nlm.nih.gov/articles/PMC6073386/) | 10.3390/ma11071237 | Beam Diameter Dependence of Performance in Thick-Layer and High-Power Selective Laser Melting of Ti-6Al-4V | 2018 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 25 | [PMC7345457](https://pmc.ncbi.nlm.nih.gov/articles/PMC7345457/) | 10.3390/ma13122813 | Selective Laser Melting of Ti-6Al-4V: The Impact of Post-processing on the Tensile, Fatigue and Biological Properties for Medical Implant Applications | 2020 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 26 | [PMC11433536](https://pmc.ncbi.nlm.nih.gov/articles/PMC11433536/) | 10.3390/ma17184548 | Effects of Process Parameters and Process Defects on the Flexural Fatigue Life of Ti-6Al-4V Fabricated by Laser Powder Bed Fusion | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 27 | [PMC9413936](https://pmc.ncbi.nlm.nih.gov/articles/PMC9413936/) | 10.3390/ma15165787 | The Influence of Dimensions and Powder Recycling on the Roughness and Mechanical Properties of Ti-6Al-4V Parts Fabricated by Laser Powder Bed Fusion | 2022 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 28 | [PMC8125373](https://pmc.ncbi.nlm.nih.gov/articles/PMC8125373/) | 10.3390/ma14092278 | Influence of Powder Bed Temperature on the Microstructure and Mechanical Properties of Ti-6Al-4V Alloy Fabricated via Laser Powder Bed Fusion | 2021 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 29 | [PMC5503397](https://pmc.ncbi.nlm.nih.gov/articles/PMC5503397/) | 10.3390/ma10030268 | Inducing Stable α + β Microstructures during Selective Laser Melting of Ti-6Al-4V Using Intensified Intrinsic Heat Treatments | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 30 | [PMC9735680](https://pmc.ncbi.nlm.nih.gov/articles/PMC9735680/) | 10.3390/ma15238528 | Interface Characterization of Bimetallic Ti-6Al-4V/Ti2AlNb Structures Prepared by Selective Laser Melting | 2022 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 31 | [PMC5667009](https://pmc.ncbi.nlm.nih.gov/articles/PMC5667009/) | 10.3390/ma10101203 | Influence of Ultrasonic Surface Rolling on Microstructure and Wear Behavior of Selective Laser Melted Ti-6Al-4V Alloy | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 32 | [PMC7435934](https://pmc.ncbi.nlm.nih.gov/articles/PMC7435934/) | 10.3390/ma13153261 | Effects of Laser Shock Peening on Microstructure and Properties of Ti–6Al–4V Titanium Alloy Fabricated via Selective Laser Melting | 2020 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 33 | [PMC5456986](https://pmc.ncbi.nlm.nih.gov/articles/PMC5456986/) | 10.3390/ma9120975 | Performance of High Layer Thickness in Selective Laser Melting of Ti6Al4V | 2016 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 34 | [PMC6765979](https://pmc.ncbi.nlm.nih.gov/articles/PMC6765979/) | 10.3390/ma12182876 | Solid-State Phase Transformations in Thermally Treated Ti–6Al–4V Alloy Fabricated via Laser Powder Bed Fusion | 2019 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 35 | [PMC7558582](https://pmc.ncbi.nlm.nih.gov/articles/PMC7558582/) | 10.3390/ma13183967 | Slurry Erosion–Corrosion Characteristics of As-Built Ti-6Al-4V Manufactured by Selective Laser Melting | 2020 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 36 | [PMC8956888](https://pmc.ncbi.nlm.nih.gov/articles/PMC8956888/) | 10.1016/j.heliyon.2022.e09122 | Bioactive and antimicrobial macro-/micro-nanoporous selective laser melted Ti–6Al–4V alloy for biomedical applications | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 37 | [PMC10611763](https://pmc.ncbi.nlm.nih.gov/articles/PMC10611763/) | 10.1038/s41598-023-45258-1 | Understanding the hot isostatic pressing effectiveness of laser powder bed fusion Ti-6Al-4V by in-situ X-ray imaging and diffraction experiments | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 38 | [PMC9880387](https://pmc.ncbi.nlm.nih.gov/articles/PMC9880387/) | 10.1016/j.dib.2023.108911 | Dataset of process-structure-property feature relationship for laser powder bed fusion additive manufactured Ti-6Al-4V material. | 2023 | 数据论文 | Ti-6Al-4V | 是 | 低 |
| 39 | [PMC5455917](https://pmc.ncbi.nlm.nih.gov/articles/PMC5455917/) | 10.3390/ma7064803 | Manufacturing and Characterization of Ti6Al4V Lattice Components Manufactured by Selective Laser Melting | 2014 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 40 | [PMC10972332](https://pmc.ncbi.nlm.nih.gov/articles/PMC10972332/) | 10.3390/mi15030348 | Surface Roughness of Interior Fine Flow Channels in Selective Laser Melted Ti-6Al-4V Alloy Components | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 41 | [PMC6428353](https://pmc.ncbi.nlm.nih.gov/articles/PMC6428353/) | 10.1007/s11665-018-3477-5 | Processing Parameter Effects on Residual Stress and Mechanical Properties of Selective Laser Melted Ti6Al4V | 2018 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 42 | [PMC13413037](https://pmc.ncbi.nlm.nih.gov/articles/PMC13413037/) | 10.3390/ma19143049 | Laser Powder Bed Fusion Processing of Ti-6Al-4V Powders with Offsize and Wide Particle Size Distributions—Process Optimization | 2026 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 43 | [PMC11052529](https://pmc.ncbi.nlm.nih.gov/articles/PMC11052529/) | 10.3390/ma17081929 | In Situ Microstructure Modification Using a Layerwise Surface-Preheating Laser Scan of Ti-6Al-4V during Laser Powder Bed Fusion | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 44 | [PMC7200685](https://pmc.ncbi.nlm.nih.gov/articles/PMC7200685/) | 10.1038/s41598-020-63281-4 | Computational Assessment of Thermokinetics and Associated Microstructural Evolution in Laser Powder Bed Fusion Manufacturing of Ti6Al4V Alloy | 2020 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 45 | [PMC11722556](https://pmc.ncbi.nlm.nih.gov/articles/PMC11722556/) | 10.3390/ma18010006 | Cost-Effective Laser Powder Bed Fusion of Ti-6Al-4V Grade 5: The Effect of Expanding Powder Size Distribution on Mechanical Performance | 2024 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 46 | [PMC8269598](https://pmc.ncbi.nlm.nih.gov/articles/PMC8269598/) | 10.3390/ma14133603 | Directionally-Dependent Mechanical Properties of Ti6Al4V Manufactured by Electron Beam Melting (EBM) and Selective Laser Melting (SLM) | 2021 | 研究论文 | Ti-6Al-4V | 是 | 高 |
| 47 | [PMC7999427](https://pmc.ncbi.nlm.nih.gov/articles/PMC7999427/) | 10.3390/ma14061400 | Modelling the Variability and the Anisotropic Behaviour of Crack Growth in SLM Ti-6Al-4V | 2021 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 48 | [PMC12295017](https://pmc.ncbi.nlm.nih.gov/articles/PMC12295017/) | 10.3390/jfb16070230 | The Impact of As-Built Surface Characteristics of Selective-Laser-Melted Ti-6Al-4V on Early Osteoblastic Response for Potential Dental Applications | 2025 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 49 | [PMC5344552](https://pmc.ncbi.nlm.nih.gov/articles/PMC5344552/) | 10.3390/ma10010035 | Customized a Ti6Al4V Bone Plate for Complex Pelvic Fracture by Selective Laser Melting | 2017 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 50 | [PMC12430090](https://pmc.ncbi.nlm.nih.gov/articles/PMC12430090/) | 10.3390/ma18174177 | Polar Cryogenic Impact Behavior of Selective Laser Melted Ti-6Al-4V Alloy: Effects of Scanning Strategies and Notch Orientation | 2025 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 51 | [PMC12608206](https://pmc.ncbi.nlm.nih.gov/articles/PMC12608206/) | 10.3390/ma18215056 | Proportional Multiaxial Fatigue Behavior and Life Prediction of Laser Powder Bed Fusion Ti-6Al-4V with Critical Plane-Based Building Direction Variations | 2025 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 52 | [PMC9656971](https://pmc.ncbi.nlm.nih.gov/articles/PMC9656971/) | 10.3390/ma15217585 | Numerical Simulation in the Melt Pool Evolution of Laser Powder Bed Fusion Process for Ti6Al4V | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 53 | [PMC10301914](https://pmc.ncbi.nlm.nih.gov/articles/PMC10301914/) | 10.3390/ma16124341 | Nano-Mechanical Behavior of Ti6Al4V Alloy Manufactured Using Laser Powder Bed Fusion | 2023 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 54 | [PMC6594992](https://pmc.ncbi.nlm.nih.gov/articles/PMC6594992/) | 10.1038/s41598-019-45696-w | Investigation into using resonant frequency measurements to predict the mechanical properties of Ti-6Al-4V manufactured by selective laser melting | 2019 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 55 | [PMC13027919](https://pmc.ncbi.nlm.nih.gov/articles/PMC13027919/) | 10.3390/ma19061049 | Microstructural Evolution and Mechanical Properties of LPBF Ti-6Al-4V with Different Process Parameters | 2026 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 56 | [PMC7589971](https://pmc.ncbi.nlm.nih.gov/articles/PMC7589971/) | 10.3390/ma13204666 | Wetting Kinetics and Microstructure Analysis of BNi2 Filler Metal over Selective Laser Melted Ti-6Al-4V Substrate | 2020 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 57 | [PMC12113634](https://pmc.ncbi.nlm.nih.gov/articles/PMC12113634/) | 10.3390/ma18102314 | Simulation Study on the Impact of Melt Track Overlap Rate on the Forming Result During the Selective Laser Melting of Ti-6Al-4V Alloy | 2025 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 58 | [PMC13608174](https://pmc.ncbi.nlm.nih.gov/articles/PMC13608174/) | 10.3390/ma19183973 | Volumetric Infiltration of Brushite and Monetite Cements into Laser Powder Bed Fusion Ti-6Al-4V Lattices: A Feasibility Study of Lattice Geometry and Cement Formulation | 2026 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 59 | [PMC13764762](https://pmc.ncbi.nlm.nih.gov/articles/PMC13764762/) | 10.3390/ma19214575 | Understanding Spatter and Its Spatial Variations in Laser Powder Bed Fusion of Ti6Al4V | 2026 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 60 | [PMC11242932](https://pmc.ncbi.nlm.nih.gov/articles/PMC11242932/) | 10.3390/ma17133322 | Comparison on the Electrochemical Corrosion Behavior of Ti6Al4V Alloys Fabricated by Laser Powder Bed Fusion and Casting | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 61 | [PMC10707232](https://pmc.ncbi.nlm.nih.gov/articles/PMC10707232/) | 10.3390/ma16237341 | Microstructural Characteristics and Material Failure Mechanism of SLM Ti-6Al-4V-Zn Alloy | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 62 | [PMC6778933](https://pmc.ncbi.nlm.nih.gov/articles/PMC6778933/) | 10.1155/2019/3212594 | A Further Analysis on Ti6Al4V Lattice Structures Manufactured by Selective Laser Melting | 2019 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 63 | [PMC11173499](https://pmc.ncbi.nlm.nih.gov/articles/PMC11173499/) | 10.3390/ma17112639 | Influence of Pre- and Post-Contouring Strategies to Downskin Sloped Surfaces in Laser Powder-Bed Fusion (L-PBF) Additive Manufacturing | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 64 | [PMC5456486](https://pmc.ncbi.nlm.nih.gov/articles/PMC5456486/) | 10.3390/ma9020106 | Fatigue of Ti6Al4V Structural Health Monitoring Systems Produced by Selective Laser Melting | 2016 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 65 | [PMC5472560](https://pmc.ncbi.nlm.nih.gov/articles/PMC5472560/) | 10.1038/s41598-017-03761-2 | Real-time monitoring of laser powder bed fusion process using high-speed X-ray imaging and diffraction | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 66 | [PMC11434085](https://pmc.ncbi.nlm.nih.gov/articles/PMC11434085/) | 10.3390/ma17184667 | On the Creation of a Material Bond between L-PBF-Manufactured AZ91 and Ti-6Al-4V Components in the Context of Medical Applications | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 67 | [PMC5481335](https://pmc.ncbi.nlm.nih.gov/articles/PMC5481335/) | 10.1038/s41598-017-04237-z | Metal vapor micro-jet controls material redistribution in laser powder bed fusion additive manufacturing | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 68 | [PMC12526433](https://pmc.ncbi.nlm.nih.gov/articles/PMC12526433/) | 10.3390/ma18194468 | Coefficient of Thermal Expansion of AlSi10Mg, 316L Stainless Steel and Ti6Al4V Alloys Made with Laser Powder Bed Fusion | 2025 | 研究论文 | Ti-6Al-4V | 否 | 高 |
| 69 | [PMC13765405](https://pmc.ncbi.nlm.nih.gov/articles/PMC13765405/) | 10.3390/ma19214752 | Mechanical and Fatigue Properties of a Laser Powder Bed Fusion Ti6Al4V Alloy: A Review | 2026 | 综述 | Ti-6Al-4V | 是 | 高 |
| 70 | [PMC8481248](https://pmc.ncbi.nlm.nih.gov/articles/PMC8481248/) | 10.1038/s41598-021-98631-3 | Influence of relative density on quasi-static and fatigue failure of lattice structures in Ti6Al4V produced by laser powder bed fusion | 2021 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 71 | [PMC8585259](https://pmc.ncbi.nlm.nih.gov/articles/PMC8585259/) | 10.3390/ma14216276 | The Low-Cycle Fatigue Behavior, Failure Mechanism and Prediction of SLM Ti-6Al-4V Alloy with Different Heat Treatment Methods | 2021 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 72 | [PMC12029091](https://pmc.ncbi.nlm.nih.gov/articles/PMC12029091/) | 10.3390/ma18081803 | Influence of Nb Addition on the Microstructure and Mechanical Properties of Laser Powder Bed Fusion-Fabricated Ti6Al4V Alloy | 2025 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 73 | [PMC7557585](https://pmc.ncbi.nlm.nih.gov/articles/PMC7557585/) | 10.3390/ma13183940 | Effect of Laser Rescanning on the Characteristics and Residual Stress of Selective Laser Melted Titanium Ti6Al4V Alloy | 2020 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 74 | [PMC8367833](https://pmc.ncbi.nlm.nih.gov/articles/PMC8367833/) | 10.1016/j.bioactmat.2021.05.025 | Porous tantalum structure integrated on Ti6Al4V base by Laser Powder Bed Fusion for enhanced bony-ingrowth implants: In vitro and in vivo validation | 2021 | 研究论文 | Ti-6Al-4V | 是 | 中 |
| 75 | [PMC8867574](https://pmc.ncbi.nlm.nih.gov/articles/PMC8867574/) | 10.1021/acsomega.1c06246 | Effects of Process Parameters on the Corrosion Resistance and Biocompatibility of Ti6Al4V Parts Fabricated by Selective Laser Melting | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 76 | [PMC9267508](https://pmc.ncbi.nlm.nih.gov/articles/PMC9267508/) | 10.3390/ma15134473 | Microstructure and Electrochemical Behavior of a 3D-Printed Ti-6Al-4V Alloy | 2022 | 研究论文 | Ti-6Al-4V | 否 | 高 |
| 77 | [PMC6954014](https://pmc.ncbi.nlm.nih.gov/articles/PMC6954014/) | 10.1007/s11837-017-2661-7 | Using Laser Ultrasound to Detect Subsurface Defects in Metal Laser Powder Bed Fusion Components | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 78 | [PMC7642809](https://pmc.ncbi.nlm.nih.gov/articles/PMC7642809/) | 10.1016/j.dib.2020.106443 | Single tracks data obtained by selective laser melting of Ti6Al4V with a small laser spot diameter | 2020 | 数据论文 | Ti-6Al-4V | 否 | 中 |
| 79 | [PMC11259684](https://pmc.ncbi.nlm.nih.gov/articles/PMC11259684/) | 10.1016/j.jds.2024.04.007 | Characteristics and biological responses of selective laser melted Ti6Al4V modified by micro-arc oxidation | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 80 | [PMC10458440](https://pmc.ncbi.nlm.nih.gov/articles/PMC10458440/) | 10.3390/mi14081642 | Optimising Surface Roughness and Density in Titanium Fabrication via Laser Powder Bed Fusion | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 81 | [PMC9962850](https://pmc.ncbi.nlm.nih.gov/articles/PMC9962850/) | 10.3390/jfb14020063 | Effect of Heat Treatment on Osteoblast Performance and Bactericidal Behavior of Ti6Al4V(ELI)-3at.%Cu Fabricated by Laser Powder Bed Fusion | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 82 | [PMC7729448](https://pmc.ncbi.nlm.nih.gov/articles/PMC7729448/) | 10.3390/ma13235584 | Selective Laser Melting and Electron Beam Melting of Ti6Al4V for Orthopedic Applications: A Comparative Study on the Applied Building Direction | 2020 | 研究论文 | Ti-6Al-4V | 否 | 高 |
| 83 | [PMC5459110](https://pmc.ncbi.nlm.nih.gov/articles/PMC5459110/) | 10.3390/ma10020145 | Modeling of Processing-Induced Pore Morphology in an Additively-Manufactured Ti-6Al-4V Alloy | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 84 | [PMC8950065](https://pmc.ncbi.nlm.nih.gov/articles/PMC8950065/) | 10.3390/mi13030408 | Effect of Porosity on Dynamic Response of Additive Manufacturing Ti-6Al-4V Alloys | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 85 | [PMC9374674](https://pmc.ncbi.nlm.nih.gov/articles/PMC9374674/) | 10.1038/s41598-022-18096-w | In situ melt pool measurements for laser powder bed fusion using multi sensing and correlation analysis | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 86 | [PMC6472056](https://pmc.ncbi.nlm.nih.gov/articles/PMC6472056/) | 10.3390/ma12060930 | Effect of Process Parameters and High-Temperature Preheating on Residual Stress and Relative Density of Ti6Al4V Processed by Selective Laser Melting | 2019 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 87 | [PMC10648167](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648167/) | 10.3390/ma16216992 | Functionality and Mechanical Performance of Miniaturized Non-Assembly Pin-Joints Fabricated in Ti6Al4V by Laser Powder Bed Fusion | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 88 | [PMC7915358](https://pmc.ncbi.nlm.nih.gov/articles/PMC7915358/) | 10.3390/ma14040737 | Fatigue Failure from Inner Surfaces of Additive Manufactured Ti-6Al-4V Components | 2021 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 89 | [PMC9965575](https://pmc.ncbi.nlm.nih.gov/articles/PMC9965575/) | 10.3390/mi14020354 | Research on Residual Stresses and Microstructures of Selective Laser Melted Ti6Al4V Treated by Thermal Vibration Stress Relief | 2023 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 90 | [PMC11174121](https://pmc.ncbi.nlm.nih.gov/articles/PMC11174121/) | 10.3390/ma17112565 | Model-Based Sensitivity Analysis of the Temperature in Laser Powder Bed Fusion | 2024 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 91 | [PMC11754831](https://pmc.ncbi.nlm.nih.gov/articles/PMC11754831/) | 10.1038/s41467-025-56267-1 | Active learning framework to optimize process parameters for additive-manufactured Ti-6Al-4V with high strength and ductility | 2025 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 92 | [PMC13567676](https://pmc.ncbi.nlm.nih.gov/articles/PMC13567676/) | 10.3390/ma19173784 | Investigation of the Corrosion and Wear Behavior of Electrochemically Deposited Zn-Co-Graphene-TiO2 Nanocomposite Coatings on Ti6Al4V Substrates Fabricated by Selective Laser Melting (SLM) | 2026 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 93 | [PMC9694410](https://pmc.ncbi.nlm.nih.gov/articles/PMC9694410/) | 10.1016/j.heliyon.2022.e11725 | Influence of the thermal-fluid behavior on the microstructure evolution during the process of selective laser melting of Ti6Al4V | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 94 | [PMC5706191](https://pmc.ncbi.nlm.nih.gov/articles/PMC5706191/) | 10.3390/ma10111244 | Mesoporous Bioactive Glass Functionalized 3D Ti-6Al-4V Scaffolds with Improved Surface Bioactivity | 2017 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 95 | [PMC8953129](https://pmc.ncbi.nlm.nih.gov/articles/PMC8953129/) | 10.3390/ma15062047 | Additive Manufacturing of AlSi10Mg and Ti6Al4V Lightweight Alloys via Laser Powder Bed Fusion: A Review of Heat Treatments Effects | 2022 | 综述 | Ti-6Al-4V | 是 | 高 |
| 96 | [PMC12843397](https://pmc.ncbi.nlm.nih.gov/articles/PMC12843397/) | 10.3390/ma19020401 | Effect of Post-Printing Methods on the Microstructure and Mechanical Properties of Ti6Al4V Titanium Alloy Samples Fabricated Using Laser Powder Bed Fusion | 2026 | 研究论文 | Ti-6Al-4V | 是 | 低 |
| 97 | [PMC13515653](https://pmc.ncbi.nlm.nih.gov/articles/PMC13515653/) | 10.3390/mi17080890 | Effects of Sandblasting at Different Angles Combined with Subsequent Acid Pickling on the Microstructure and Surface Properties of SLM-Formed Ti-6Al-4V Alloy | 2026 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 98 | [PMC9781265](https://pmc.ncbi.nlm.nih.gov/articles/PMC9781265/) | 10.3390/ma15249072 | Optimisation of Selective Laser Melted Ti6Al4V Functionally Graded Lattice Structures Accounting for Structural Safety | 2022 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 99 | [PMC6213716](https://pmc.ncbi.nlm.nih.gov/articles/PMC6213716/) | 10.3390/ma11101856 | Configuration Optimization Design of Ti6Al4V Lattice Structure Formed by SLM | 2018 | 研究论文 | Ti-6Al-4V | 否 | 中 |
| 100 | [PMC12019387](https://pmc.ncbi.nlm.nih.gov/articles/PMC12019387/) | 10.1038/s41598-025-98349-6 | Effect of processing on microstructure, mechanical properties, corrosion and biocompatibility of additive manufacturing Ti-6Al-4V orthopaedic implants | 2025 | 研究论文 | Ti-6Al-4V | 是 | 高 |
