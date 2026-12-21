# 题目：面向材料研发的文献知识体与多Agent系统Demo

## 一、必须回答的五个问题（对应交付物）

| 面试题 | 一句话回答 |
|---|---|
| [1）专家需求与真实场景](#q1) | 工程师要挑下一轮试验的方案，强度和延伸率必须在同一组试样上同时达标。 |
| [2）知识体设计与功能控制点](#q2) | 我给每组试样一个编号，把工艺、组织、性能和原文位置连在一起。 |
| [3）数据处理与多Agent流水线](#q3) | 模型分工读表、复核、判断能否比较，本地程序对照原始单元格，数值对不上就拒绝写入。 |
| [4）Demo与验证](#q4) | 同样 15 道题，查全库答对 15 道，只读最相关的 4 段答对 12 道。让后者读完全部材料，差距就消失了。 |
| [5）复盘与团队协作](#q5) | 我会先用新论文验证最容易漏掉的错误，也就是数字抄对了，却抄到了另一组试样名下。 |

[选型与实现细节](#design) · [演示命令](#demo) · [参考数据](#evidence) · [100 篇文献清单](#catalog)

**30 秒开场**

我选了激光打印的 Ti-6Al-4V 钛合金，想解决一个很具体的问题。工程师看完一批论文，怎么知道哪种工艺值得复验？我先给 100 篇论文做了索引，再从其中 10 篇整理出 25 组试样、64 条性能数据。每个数字都能查回原文，还可以检查模型有没有把不同组的数据混起来。

<a id="q1"></a>

### 1）专家需求与真实场景

<details>
<summary>展开原题全文</summary>

> 写出至少5个具体使用场景。每个场景包括：用户角色（材料专家/研发负责人/数据工程师）、触发条件、输入、典型查询、期望输出、对研发决策的影响、失败代价。并说明：现有检索或朴素RAG为什么不够，知识体必须提供什么额外能力。

</details>

**回答**

工程师希望材料既能承受较大的拉力，又能在拉断前有足够的变形。前者看抗拉强度，后者可以看延伸率。关键是这两项要求得由**同一组试样**同时满足。这里的「一组」指论文中按同样的工艺和测试方向归在一起的试件。

下面每个「典型查询」都能直接复制到演示页面。「期望输出」包括查询结果和需要结合原表做的核对，最后一行说明系统应具备的能力。朴素 RAG 指先检索几个相关片段，再根据这些片段回答。

#### 场景一　研发负责人只有一轮预算，哪组值得复验？

| 字段 | 回答 |
|---|---|
| 用户角色 | 研发负责人 |
| 触发条件 | 下一轮只够复验一组，需要先判断有没有论文报告过同时达标的试样。 |
| 输入 | 多步热处理、三态组织、抗拉强度（UTS）至少 1090 MPa、延伸率至少 18%。按论文报告的中心值筛选，即「±」左边的数字。 |
| 典型查询 | 多步热处理后，哪些三态组织试样的 UTS ≥ 1090 MPa 且延伸率 ≥ 18%？ |
| 期望输出 | 界面提示「当前证据不足」。把门槛放宽到 1080 MPa 和 15% 后查回两组，再与原门槛比较。水平组强度差 1 MPa，竖直组延伸率差 2.2 个百分点。 |
| 对研发决策的影响 | 不把任何一组列为已达标。如果允许探索性复验，优先复验水平组，看看 1 MPa 的差距是否稳定。 |
| 失败代价 | 把两组的最优值拼起来，会浪费唯一一轮预算去复现论文没有报告过的组合。 |
| 现有检索或朴素RAG为什么不够 | 即使找到了正确的表格，也可能把竖直组的 1092 MPa 和水平组的 18.5% 拼在一起。 |
| 知识体必须提供什么额外能力 | 按试样编号和取向配对两项指标，逐组检查两个门槛，同时保留原表行号和波动范围。 |

[这篇论文的表 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 有两行很容易被混在一起。两组用了同样的热处理，拉伸方向不同。

| 试样 | 抗拉强度 | 延伸率 | 判断 |
|---|---:|---:|---|
| HLT-H，水平 | 1089 ± 8 MPa | **18.5 ± 4.1%** | 强度差 1 MPa |
| HLT-V，竖直 | **1092 ± 2 MPa** | 15.8 ± 2.8% | 延伸率差 2.2 个百分点 |

#### 场景二　850 °C 保温后，先试炉冷还是水淬？

| 字段 | 回答 |
|---|---|
| 用户角色 | 材料专家（热处理工程师） |
| 触发条件 | 炉次排期前，团队已经确定加热温度和时间，需要选第一轮的冷却方式。 |
| 输入 | 论文 PMC8911846，850 °C 保温 2 小时，比较随炉冷却和水淬两组。 |
| 典型查询 | PMC8911846 中 850 °C 炉冷和水淬的抗拉强度及延伸率分别是多少？ |
| 期望输出 | [表 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC8911846/)中，炉冷组为 986 MPa、13%，水淬组为 930 MPa、10.4%。 |
| 对研发决策的影响 | 这次对照中炉冷组两项数值都更高。我会先安排炉冷，保留水淬组作对照。 |
| 失败代价 | 误用同表 1020 °C 炉冷组的 14.5%，会高估 850 °C 方案的延伸率，可能需要重新排炉。 |
| 现有检索或朴素RAG为什么不够 | 只搜「炉冷」会同时命中不同温度的多行，截取片段时还可能丢掉表头。 |
| 知识体必须提供什么额外能力 | 保留温度、时间、冷却方式与试样行的对应关系，固定前两个条件后再比较冷却方式。 |

#### 场景三　两篇论文的打印参数相同，强度可以取平均吗？

| 字段 | 回答 |
|---|---|
| 用户角色 | 材料专家 |
| 触发条件 | 整理原始态强度参考值时，发现两篇论文标称打印参数相同，报告值却差了一百多 MPa。 |
| 输入 | [论文 A 的 S8](https://pmc.ncbi.nlm.nih.gov/articles/PMC11433528/) 和[论文 B 的 S0-as-build](https://pmc.ncbi.nlm.nih.gov/articles/PMC12787245/) 两组原始态试样，比较抗拉强度和测试条件。 |
| 典型查询 | 哪些原始态抗拉强度存在跨文献差异？ |
| 期望输出 | S8 为 805 ± 38 MPa，S0-as-build 为 914 ± 5 MPa。按较小值计算，相差约 13.5%。S8 的拉伸方向仍需核实。回放中的「两篇试样数不一致」是未经证实的模型意见，不能当成差异原因。 |
| 对研发决策的影响 | 保留两个原值，先核对取向和标距（测量伸长量时的初始长度），再决定能否合并。 |
| 失败代价 | 直接平均可能掩盖测试条件的影响，让团队用错选材参考值。 |
| 现有检索或朴素RAG为什么不够 | 检索到一篇就能给出看似完整的答案，却可能漏掉另一篇。即使两篇都找到，也无法仅凭打印参数判断可比性。 |
| 知识体必须提供什么额外能力 | 跨论文匹配工艺和指标，标出差异与缺失条件，保留双方证据供专家复核。 |

#### 场景四　评审表中的 1512 MPa 能用于受拉零件吗？

| 字段 | 回答 |
|---|---|
| 用户角色 | 材料专家（力学试验工程师） |
| 触发条件 | 选材评审表只写了「强度 1512 MPa」，工程师需要确认载荷类型。 |
| 输入 | 论文 PMC8509325，原始态和 1000 °C 热处理态，待核对的数值为 1512 MPa。 |
| 典型查询 | PMC8509325 的抗压强度如何变化？ |
| 期望输出 | [压缩试验原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC8509325/)报告的抗压强度从原始态的 1512 MPa 降至热处理后的 1182 MPa。 |
| 对研发决策的影响 | 把这两项放进压缩复验清单。受拉零件另查拉伸试验数据。 |
| 失败代价 | 把抗压值填入抗拉栏，可能让缺少拉伸证据的方案通过初筛。 |
| 现有检索或朴素RAG为什么不够 | 抗压和抗拉都用 MPa。只匹配「强度」和单位，容易漏掉描述试验方法的上下文。 |
| 知识体必须提供什么额外能力 | 将载荷类型和指标分别存储，按指标筛选，再返回对应试验方法和原文。 |

#### 场景五　屈服强度空着，能用相邻列的 1007 MPa 补上吗？

| 字段 | 回答 |
|---|---|
| 用户角色 | 数据工程师 |
| 触发条件 | 导入训练集时，发现 950 °C 退火组缺少屈服强度，旁边却有一个强度数值。 |
| 输入 | 论文 PMC8875346 表 4，950 °C 退火组，目标字段为屈服强度（YS）。 |
| 典型查询 | PMC8875346 950 °C 退火的屈服强度是多少？ |
| 期望输出 | 返回「当前证据不足」。核对[表 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC8875346/)可见 1007 MPa 属于抗拉强度，当前没有收录这组的屈服强度。 |
| 对研发决策的影响 | 保留空值，交专家补查。这组数据仍可用于抗拉强度分析。 |
| 失败代价 | 错误标签会进入训练集，后续用模型筛选配方时可能高估屈服强度。 |
| 现有检索或朴素RAG为什么不够 | 相邻列同样包含「强度」和 MPa，按相关性取最接近的数字容易填错列。 |
| 知识体必须提供什么额外能力 | 把原列名映射到明确指标，缺少目标指标时拒答，并允许回查已收录的列。 |

<a id="q2"></a>

### 2）知识体设计与功能控制点

<details>
<summary>展开原题全文</summary>

> 给出知识体最小schema：节点、边、属性、证据字段（来源文献、原文位置、抽取Agent版本、验证状态、置信度、版本号）。说明存储选型及理由。列出面向真实场景的功能清单，至少覆盖：多跳查询、跨文献冲突表示、证据溯源、权限与审计、版本化、人工复核入口。
>
> 给出关键控制点及指标，至少选择并定义6项：实体/关系抽取F1、证据溯源覆盖率、跨文献冲突检出率、错误写入拦截率、多跳查询成功率、知识体增强查询 vs 朴素RAG胜率、每篇Token成本、p95查询延迟、人工复核率。

</details>

**回答**

我把知识体理解成一本**可以按条件筛选、每个数都能查回原文的实验记录簿**。记录的基本单位是一篇论文中的一组试样。一篇论文有水平组和竖直组，我就给它们两个编号。

以刚才的水平组为例。有人问「1089 MPa 是怎么来的」，我可以把这组试样从头讲到尾。

| 要核对的事 | 水平组 HLT-H 的记录 |
|---|---|
| 用了什么材料？ | Ti-6Al-4V 粉末，铝 6.52%、钒 4.27%，见表 1 |
| 怎么做的？ | 激光打印后依次在 950、850、750、650 °C 保温，每步 2 小时，见第 2.2 节 |
| 内部组织什么样？ | 显微观察中可见片层、短棒和等轴三种形态的 α 相，论文称为三态组织，见图 5 |
| 怎么测的？ | 室温水平拉伸，表 2 的 HLT-H 行给出抗拉强度 1089 ± 8 MPa、延伸率 18.5 ± 4.1% |

把材料、工艺、组织、试样和测量值看作几个对象，把「用了什么」「经过什么处理」「测得什么」这些关系连起来，就是这里的知识体。**多跳查询**就是沿着这些关系查下去。比如先找做过多步热处理的试样，再筛出有三态组织的试样，最后检查每组的强度和延伸率。

#### 最小 schema（数据结构）

以 [PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) 为例，`PMC10648098/HLT-H` 标识水平组，末尾再加 `/UTS` 就能指向这一组的抗拉强度。版本号决定查看哪一次建库的结果。同一篇论文中的 HLT-V 是另一个试样编号。

| 节点 | 边（对象之间的关系） | 属性 |
|---|---|---|
| 文献 | 报道试样，摘要提到概念 | PMC 编号、DOI、题名、年份、链接、摘要命中词及位置 |
| 粉末、工艺、组织 | 试样用了哪种粉末，经过哪些处理，观察到什么组织 | 牌号、Al/V 比例和出处，温度、时间、冷却方式、组织描述 |
| 试样状态 | 属于某篇文献，关联本组测量 | 论文编号、原试样名、取向、温度、方法、标距和其他已知条件 |
| 性能 | 某个试样测得某个指标 | 指标名、中心值、原始字符串、单位。每版同一试样同一指标最多一条 |
| 证据与版本 | 性能记录由原表或原句支持，属于一次构建 | 来源、位置、短引文、抽取者和版本、验证状态、置信分、数据版本 |
| 差异与复核 | 两条事实相互对照，触发事件及复核单 | 两端的记录编号、差异原因、时间、角色、状态、操作理由 |

[数据库定义](../matkg/db.py)中，文献、试样、性能和差异分别存表。为简化演示，工艺和组织放在试样记录里。粉末信息随文献和试样保存。若一篇论文使用多批粉末，下一版要先增加粉末批次编号。

**证据字段**　以[水平组抗拉强度](../reports/glm-facts.json)为例，逐项核对这条记录。

| 字段 | 实际内容 |
|---|---|
| 来源文献 | [PMC10648098](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648098/) |
| 原文位置 | 表 2，HLT-H 行，UTS 列，原值 1089 ± 8 MPa |
| 抽取Agent版本 | `GLMExtractAgent@glm-4.7-flash` |
| 验证状态 | `verified`，已对照所选证据核实，尚未在实验室复做 |
| 置信度 | 0.97，用于安排复核顺序 |
| 版本号 | 1，指这次建库的数据版本 |

置信分起点 0.97，测试条件写有「未核实」减 0.07，数值含约等号再减 0.10。这个分数没有做概率校准，0.97 不能读成「有 97% 的概率正确」。

#### 存储选型及理由

我选 SQLite，因为目前只有 25 个试样状态，在一台电脑上就能完成关联查询。它还可以让一次更新全部成功后再对外可见。如果导入中途出错，大家仍能查上一版。

<a id="controls"></a>

#### 功能清单与控制点

| 功能 | 实际做法 |
|---|---|
| 多跳查询 | 先限定工艺和组织，再按同一试样编号配齐所需指标，之后才比较门槛。热处理温度与拉伸试验温度分开看 |
| 跨文献冲突表示 | 不同论文、工艺描述完全一致、指标和单位相同时，用两值之差的绝对值除以较小值。超过 10% 就提示核查。条件缺失时不判断谁对，也不自动平均 |
| 证据溯源 | 返回论文链接、表号、组别、行列或正文句序，展示原值和单位，保留约值与离散量 |
| 权限与审计 | 网页只读知识库，命令行只有 reviewer 角色能处理复核单。记录候选、拒绝、写入和复核理由。角色由本机调用者声明，生产环境仍需身份认证和独立审计 |
| 版本化 | 每次成功构建生成一个新版本。发生未处理异常就取消本次更新，上一版仍可查。可用 `--version` 指定历史版本 |
| 人工复核入口 | 从「流水线」查看工单，允许驳回或重开。改值必须更正来源、重新校验并生成新版本，处理工单不能直接改事实 |

#### 关键控制点及指标

| 指标 | 计算方法 |
|---|---|
| 证据溯源覆盖率 | 有文献、原文位置、短证据、抽取版本和验证状态的已入库记录数 ÷ 全部性能记录数 |
| 错误写入拦截率 | 被拒写且前后正式数据相同的注入次数 ÷ 总注入次数 |
| 多跳查询成功率 | 返回全部正确试样、数值和证据的多跳题数 ÷ 多跳题数 |
| 知识体增强查询 vs 朴素RAG胜率 | 知识体答对且对方答错的题数 ÷ 全部题数，含平局 |
| 每篇Token成本 | 建库采用的可解析响应所报告的输入和输出用量之和 ÷ 100 篇 |
| p95查询延迟 | 将耗时从小到大排列，取覆盖 95% 查询的那一项 |
| 人工复核率（按触发计） | 涉及待核对差异的不同论文数 ÷ 深度论文数，排除人为注入 |

[查看七项实测结果](#metrics)。我现场会先讲三项。64 条性能记录都能追查，1 次注入被拦下，5 道多跳题都答全了。一次成功拦截只能说明这条校验规则在这个例子里生效。

<a id="q3"></a>

### 3）数据处理与多Agent流水线

<details>
<summary>展开原题全文</summary>

> 说明100篇文献如何解析、分块、抽取、验证、写入、版本化。多Agent设计是核心交付，不是可选项。至少定义3类Agent（如解析、抽取、验证、写入、查询规划），给出每类Agent的职责、工具白名单、输出schema、明确不能做什么、协调拓扑（黑板/Supervisor/流水线/混合）、共享状态机制、冲突仲裁规则和人工升级条件。必须论证：为什么需要多Agent而不是单Agent+工具链；估算多Agent带来的Token/延迟代价；设计至少一个失败注入场景（如抽取Agent产生格式正确但数值错误的三元组），展示系统如何拦截、记录并防止污染知识体。

</details>

**回答**

我让模型读表，让另一个角色回看原文，最后由程序决定能否写入。**10 篇深度论文里，试样、工艺和显微图的对应关系仍需人工定位。** 这是扩展到新论文时最先要验证的环节。

#### 100 篇文献如何处理？

| 环节 | 具体做法 | 交给下一步的结果 |
|---|---|---|
| 解析 | 从开放论文的 JATS XML 文件读取题名、标识、年份和摘要，清理空白 | 100 篇文献记录 |
| 分块 | 每篇摘要单独保留。深度论文按试样分组，人工把工艺段、组织图和表格行关联起来，正文数据保留章节和句序 | 100 个摘要片段、25 个试样片段，试样定位见 `data/part_*.json` |
| 抽取 | 摘要记录概念首次命中的词和位置。10 篇深度论文按列提取指标、数值和单位 | 摘要概念索引和待验证的性能记录。摘要提到「疲劳」不能据此推断疲劳寿命 |
| 验证 | [回源脚本](../tools/verify_sources.py)按定位重读原列，保存[核对数据](../data/anchors.json)。离线运行从这些文件开始，检查输入变化、试样、列名、数值和单位，模型流程另做语义复核 | 合格组取得签名，有疑点的组重读或转人工。人工定位若有误，两个步骤可能一起出错 |
| 写入 | 写入程序重算签名，通过后写入试样、性能和证据，发布前检查跨论文差异 | 本次写入 25 组试样、64 条性能记录，差异单独留档 |
| 版本化 | 每轮成功建库发布一个版本，未处理的异常触发整轮回滚 | 可以按版本查询，历史结果保留 |

**怎样处理其余 90 篇？** 先查是否有本研究自己的测量值。有原始表或正文数据的，补齐粉末来源、组别、取向、列名和定位，再走同一套检查。只在图里展示数值、合并表头无法还原或试样不明确的，留给专家。综述中的他引数据只作找原文的线索。没有可靠证据的文献继续留在摘要层。

<a id="roles"></a>

#### 每类 Agent 分别负责什么？

五个模型角色可以共用同一款模型。下表的工具白名单指控制器允许该角色读取和处理的资料。模型通过固定提示词接收资料，没有直接访问文件或数据库的工具。输出 schema 指下一步能接收的字段。

| 模型 Agent | 职责 | 工具白名单 | 输出 schema | 明确不能做什么 |
|---|---|---|---|---|
| Supervisor | 安排核查顺序 | 只读标题、摘要词项和表格标记 | `queue`，优先级和核查重点 | 新增试样或跳过验证 |
| GLMExtractAgent | 逐列提取性能 | 只读组名、表头、单元格和重试提示 | `claims`，列序号、指标、单位、中心值、原值 | 读取规则答案或写库 |
| SemanticVerifier | 检查数值是否属于这组试样和这个指标 | 对照试样上下文、原始证据和候选值 | `decision, reason`，通过、重抽或转人工及理由 | 修改数值或放行程序已拒绝的记录 |
| ConflictArbiter | 判断两篇论文能否比较 | 对照已核验值和测试条件 | `decision, reason`，差异判断及理由 | 删除任一原值或取平均替换 |
| QueryPlanner | 把用户问题转为筛选条件 | 只读原问和允许的词表 | `mode, terms`，查询方式与词项 | 修改阈值、执行 SQL 或编造实测结果 |

**本地程序分工**　这些角色直接运行代码，纯规则模式下也能独立完成建库和查询。

| 本地 Agent | 职责 | 工具白名单 | 输出 schema | 明确不能做什么 |
|---|---|---|---|---|
| ParseAgent | 整理文献与试样任务 | 摘要词典、位置校验器 | `document, tasks`，文献和任务列表 | 从摘要猜性能值 |
| ExtractAgent | 在规则模式下读表 | 列名与数字解析器 | `sid, claims`，试样编号和候选指标列表 | 自行签发验证结果 |
| VerifyAgent | 逐项核对来源 | 原列回读、十进制数比较、签名函数 | `reason, signature`，拒绝理由或通过签名 | 修改原值或写库 |
| WriteAgent | 提交已核验的整组数据 | 验签、固定数据库写入语句 | 试样和性能记录，验签失败抛出权限错误 | 接受无签名、跨版本或被改动的数据 |
| QueryAgent | 查找已验证记录 | 只读查询视图 | 答案、查询步骤、事实和文献编号 | 返回待核对候选作为正式事实 |

#### 各角色如何协作？

| 题目要求 | 共同规则及各角色如何执行 |
|---|---|
| 协调拓扑 | Supervisor 与流水线结合。调度员排顺序，本地控制器依次安排抽取、程序核对、语义复核和写入。仲裁员在发布前检查差异。查询规划员在用户提问时才参与 |
| 共享状态机制 | 用论文编号、试样编号和版本号串起一次任务。抽取员交出候选，复核员同时看到原始证据。写入员核对签名。事件和工单保存在数据库，查询员只读已发布记录 |
| 冲突仲裁规则 | 候选与原表冲突时以原表为准，只允许按明确列号整理列序和单位写法，数值错误必须重读。两篇论文各有依据时保留双方原值，仲裁员只给比较意见 |
| 人工升级条件 | 首次读错通常重读一次。第二次仍错且原列含「±」时，允许再逐列读一次。重试耗尽或语义复核要求人工判断，整组暂缓写入。跨论文差异另开工单，保留已核实数据 |

**如何防止验证后被改动？** 验证程序用本轮临时密钥计算签名（HMAC），覆盖版本、候选、试样来源和核对数据。写入前再算一次，内容变化就拒写。各程序共用一个进程，这能发现传递过程中的误改，不能防范掌握整个进程权限的人。

[规则和写入代码](../matkg/agents.py) · [调度与重试](../matkg/workflow.py) · [模型角色](../matkg/roles.py) · [查询规划](../matkg/planner.py)

#### 模型真的抄错过吗？

抄错过。上面那组水平试样，原表写的是 **1089 ± 8 MPa**，模型第一次给出了 **1081 MPa**。这个数字正好等于 1089 减 8，但原表报告的中心值是 1089。

1. 本地程序重新读取同一行、同一列，发现两者不一致，拦下这次结果。
2. 抽取员重读原列，保留完整的「1089 ± 8」。程序再次核对，复核员再检查指标和单位。
3. 两关都过了，写入程序才接收。第一次的错误仍能在[日志第 58–65 号事件](../reports/glm-events.jsonl)里看到。

#### 故障注入如何证明错误没有写进库？

| 环节 | 实际操作和结果 |
|---|---|
| 注入场景 | 复制 PMC8911846 的 HT850FC 候选，把抗拉强度和原值文本都从 986 改为 1086，单位仍为 MPa。假如门槛是 1000 MPa，这个错误就会改变筛选结果 |
| 拦截 | VerifyAgent 对照表 3 第 2 行，发现 1086 与 986 不符，返回拒绝理由，不签名 |
| 记录 | [故障报告](../reports/glm-checks.json)中状态为 `blocked` 的工单保留错误候选、拒绝理由及写入前后的校验值 |
| 防止污染 | 仍把错值交给 WriteAgent 尝试写入，验签失败触发权限错误。若写入意外成功，程序会抛错并回滚 |
| 验证结果 | 正式数据的校验值 `before` 和 `after` 相同。重新查询 HT850FC 仍是 986 MPa |

#### 为什么不用一个 Agent 加工具？

单个 Agent 配上独立校验程序，也能防住上面的数值错误。我拆开角色，是因为**抄数、判断证据和回答问题需要不同的权限**。让同一个模型只看自己写的摘要来复核，它可能把原先的错误再说一遍。我让复核员看原始列，有问题就只退回这一组重读。查询规划员连写入工具都拿不到。

分工也方便我定位错误。比如第一次读出的数就错了，应该改读表步骤。如果库里的数是对的，查询却漏了一个条件，就去查问题是怎么被翻译的。

#### 多 Agent 带来多少额外成本？

| 代价 | 只做首轮抽取（25 份响应） | 完整建库（77 份响应） | 增量 |
|---|---:|---:|---:|
| Token 消耗（模型处理的文本量） | 11,900 | 51,814 | 39,914 |
| 延迟（可解析响应的请求耗时之和） | 152.64 秒 | 426.80 秒 | 274.16 秒 |

这里还包括排程、重抽和仲裁，未计失败等待。这个差额只能估算多做这些步骤的代价，无法单独算出拆分角色的净开销。**这次语义复核没有额外否决任何一组。** 我会用第 5 题的实验验证它能多发现多少次试样错配。

<a id="q4"></a>

### 4）Demo与验证

<details>
<summary>展开原题全文</summary>

> 提交可运行demo（脚本/Notebook/容器均可），README说明环境、运行命令、样例输入输出和日志。demo需展示：至少3类Agent协作、至少10篇文献端到端运行、5个具体查询例子（含一个多跳查询）、一次故障注入及拦截记录、与朴素RAG的成对比较（至少10条查询，说明胜负或平局及理由）。允许使用公开模型API，但必须记录模型版本、prompt、Token消耗和失败重试；不得虚构运行结果。使用现成框架需说明框架边界和自研部分。

</details>

**回答**

现场我用之前真实调用模型的记录做离线回放。程序会重新核对、写入和查询，演示时不需要联网。我会分三步展示。

1. **改一次门槛。** 先查多步热处理、三态组织、抗拉强度至少 1080 MPa、延伸率至少 15%，能看到水平和竖直两组。把条件改为 1090 MPa 和 18%，就没有符合两项要求的记录了。展开证据，正好能核对第 1 题的两行数据。
2. **查一次错误。** 在「流水线」里看两条记录。水平组误读的 1081 被退回重读，最终查到 1089 MPa。另一篇论文的炉冷组被人为改成 1086，查询仍返回 986 MPa。两次错误都有记录。
3. **用同样的题做一次对照。** 用同一批证据、相同的问题解析和回答方法比较两种查法。朴素 RAG 用关键词相关度排序，只读排在前面的 4 个片段。知识体在全部已核验的试样中查找。两边都要答全试样、数值、单位和出处才算对。

最能说明差别的是第 9 题，问「含马氏体的原始态试样中，哪一个屈服强度最高？」这里比的是材料开始明显发生永久变形时的应力。朴素 RAG 找到了水平组的 1265 MPa，却漏了同篇论文竖直组的 1400 MPa。**前一个数字本身没错，错在把它当成了最高值。**

15 道题里，知识体答对 15 道，朴素 RAG 答对 12 道。把 RAG 能读的范围扩大到全部 125 个片段，它也答对了 15 道。我的结论是，在这批题里，找最大值和列出所有达标组时，漏读一行就可能改变答案。这个实验没有证明知识体对所有问题都更好。

这次还单独测了大模型理解问题的能力。15 道题里，9 道采用模型给出的计划，5 道改用本地规则，1 道因证据范围不支持而拒答。比如 1080 MPa 和 15% 那道题，模型漏掉了「多步热处理」，系统改用规则解析原问题。这个结果应当算整个系统的成绩。

#### 逐项演示与交付位置

| 题目要求 | 现场如何展示或核对 |
|---|---|
| 可运行 Demo | [本地脚本](../demo.py)提供命令行和网页。现场用 `replay` 重放已有模型响应，重新执行本地校验 |
| 环境 | Python 3.10+ 标准库及浏览器，依赖说明见 [README](../README.md) |
| 运行命令 | 按[启动步骤](#demo)运行 `serve --mode replay`，浏览器打开本地页面 |
| 样例输入输出 | 输入「PMC8911846 HT850FC 的抗拉强度是多少？」，预期得到 986 MPa 和表 3 第 2 行的定位 |
| 日志 | 在「流水线」查看处理记录，或按试样编号查[事件日志](../reports/glm-events.jsonl) |
| 至少 3 类 Agent 协作 | 跟踪 HLT-H，从抽取、数值核验、退回重读、语义复核一直看到签名核对和写入 |
| 至少 10 篇端到端运行 | [10 篇深度论文](#deep)从已整理的证据出发，按试样抽取、验证、写入，最终可查询 25 组试样 |
| 5 个具体查询（含多跳） | [7 个可复制的例子](#examples)中，第一题沿工艺、组织、试样找到两项性能，是多跳查询 |
| 故障注入及拦截记录 | 查[拦截工单](../reports/glm-checks.json)中的 `blocked`，再查 HT850FC，确认 1086 没有替换 986 |
| 与朴素 RAG 成对比较 | [15 题逐题结果和理由](#pairs)，知识体 3 胜、12 平、0 负。参考答案要求完整，漏掉一个符合条件的试样就算错 |
| 框架边界 | Python 标准库处理文件、数据库及本地服务，浏览器负责展示，未使用第三方 Agent 框架 |
| 自研部分 | 角色分工、任务调度、核验签名、冲突筛查、查询和成对评分 |

#### 在线模型调用如何核对？

| 记录项 | 记录内容和出处 |
|---|---|
| 模型版本 | 本次建库用到 `glm-4.7-flash` 和 `glm-4-flash-250414`，可逐条查[入库事实](../reports/glm-facts.json) |
| prompt（提示词） | [最终轮请求](../reports/glm-calls.jsonl)和[前五轮历史](../reports/glm-history.jsonl)保存各角色的提示词 |
| Token 消耗 | 六轮开发中可统计的用量为 72,366 Token。另有 81 次失败未报告用量。第 3 题只统计完整建库采用的响应，现场离线回放新增用量为 0 |
| 失败重试 | [请求统计](../reports/glm-attempts.json)共 201 次在线尝试，含 79 次接口重试。读错数值后重新抽取另记在事件日志中 |

<a id="q5"></a>

### 5）复盘与团队协作

<details>
<summary>展开原题全文</summary>

> 复盘：如果由一群领域专家共同推进，哪些决策需要明确？哪些接口/标准最容易扯皮？你的方案中哪些是临时假设？如果给你两周真实开发时间，你会先验证哪个假设、做什么最小实验？列出3个最大风险及缓解措施。

</details>

**回答**

#### 哪些决策需要明确？

| 决策 | 谁负责 | 需要定下什么 |
|---|---|---|
| 哪些记录属于同一组试样 | 材料专家 | 定义何时按粉末批次、热处理和取向拆组，确认组织图能代表哪些组 |
| 哪些结果能放在一起比较 | 测试工程师 | 确定载荷、标距、方向和指标定义中哪些必须一致 |
| 有争议的数据能否用于选材 | 领域专家裁决证据，研发负责人决定是否采用 | 明确谁能解除待复核状态，数据工程师负责保留原值、理由和版本 |

#### 哪些接口或标准最容易产生分歧？

| 接口或标准 | 分歧举例 | 我的建议 |
|---|---|---|
| 材料专家交给抽取程序的试样编号 | 一张显微图能否同时标给水平和竖直组？ | 单独记录图号、适用组别和依据，归属不明交人工 |
| 测试工程师交给数据库的指标名称 | 总延伸率和均匀延伸率都可能写作 EL，能否共用一列？ | 保留原列名，拆成不同指标，定义不明时暂停比较 |
| 复核系统交给查询系统的状态 | 点击处理工单后，旧数据是否立即改变？ | 工单只记录处置意见。改值需更正证据并重新建库，查询指定版本 |

#### 哪些是临时假设？

| 当前假设 | 什么时候会失效 |
|---|---|
| 每篇深度论文只取一种目标粉末 | 一篇论文比较多批粉末，需要增加批次编号 |
| 同一处理组的显微图可供不同取向参考 | 取向影响组织时，需要按观察方向分别取证 |
| 同工艺下同指标相差超过 10% 就提醒复核 | 不同指标的正常波动范围不同，需按指标校准阈值 |

#### 两周内先验证哪个假设？

**换一篇没见过的论文，增加语义复核能否减少试样错配？** 目前试样归属有人参与。假如最初就把水平组标成竖直组，单元格里的数值即使全对，团队仍会选错方向。

#### 两周里怎么做最小实验？

- **第 1–2 天**　从其余 90 篇中挑 20 篇，包含多层表头、多取向和只在正文报告数值的论文。用其中 5 篇让团队统一标注方法。
- **第 3–5 天**　另外 15 篇由两位专家分别标注，互相看不到答案，也不看系统输出。有分歧时请第三人裁决，证据仍不够就标记待定。
- **第 6–8 天**　同一批数据跑两遍。第一遍只核对单元格，第二遍增加语义复核，让复核员核对原文里的试样和方向。再故意交换相邻行的方向标签，看哪种方法能发现。
- **第 9–10 天**　比较错写了多少组、漏掉了多少组、专家每篇要花几分钟。我建议这一轮先要求没有跨试样误写，且能正确收录至少 80% 的可判定记录。达不到就继续由人确认后再发布。这是拟议标准，尚未实测。

#### 三个最大的风险

| 最大风险 | 缓解措施 |
|---|---|
| 数值抄对了，却属于另一组试样 | 对照表头、行名和方向，归属不清就暂缓整组写入 |
| 单位一样，试验方法却不同 | 记录载荷、标距和方向，条件缺失时并排展示，禁止直接平均 |
| 只在精心挑选的论文上表现好 | 按难度抽取未见论文，统计漏提和人工时间，连无法判断的样本一起报告 |

<a id="design"></a>

## 二、选型与实现细节

### 项目范围和选型

> 背景：我们是AI4Mat企业，招聘多Agent系统方向候选人。请你在一个受控范围内，完成一个“100篇材料研发文献→可查询、可溯源、可验证的知识体”的demo。我们重点考察你能否在真实约束下做系统设计，而不是只搭一个RAG聊天界面。

#### 任务范围与数据约束

> 1. 选择一个明确的材料子领域（如某类合金、固态电解质、催化材料等），从公开可获取的文献中选择100篇，提交文献清单（DOI/arXiv ID/链接、标题、年份、类型、材料体系、是否含性能表格、抽取难度标注）。允许聚焦子领域，但须说明选择依据。
>
> 2. 不提交受版权保护的PDF全文，只提交文献ID/链接和必要的短引文片段。
>
> 3. 100篇采用分层处理：全部完成元数据和摘要级结构化；至少10篇完成“成分–工艺–结构–性能”关系抽取、验证和端到端查询演示；其余文献说明如何按同一流水线扩展。

| 选什么 | 我的选择 | 为什么这样选 |
|---|---|---|
| 材料 | Ti-6Al-4V 钛合金 | 同一牌号下，有不同热处理和试样取向的公开数据，便于检查系统能否分清试样 |
| 制备工艺 | 激光粉末床熔融，简称 LPBF | 用激光逐层熔化金属粉末成形。检索时也检查 SLM、L-PBF、PBF-LB 等写法，排除电子束熔融的对照数据 |
| 研究问题 | 热处理如何对应显微组织和力学性能 | 同一篇论文里就有可对照的组别，能回到原表逐项核实。组间关联不能单独证明因果 |
| 文献 | 用 OpenAlex 找候选，读 PubMed Central（PMC）的开放论文 | PMC 给每篇论文分配唯一编号，并提供带章节、表格和列名的结构化文件，便于定位 |
| 存储 | SQLite 存关系，JSON 保存原始报告值、定位和调用记录 | 适合本地演示，支持整批写入、历史版本和按试样查找，无需部署数据库服务 |
| 多 Agent | 本地程序协调五个模型角色，保留纯规则对照 | 让模型处理列名含义和自然语言，数值核对与发布由可重复执行的代码完成 |
| 运行环境 | Python 3.10+ 标准库、原生 JavaScript 和 SVG 图表 | 在 Windows、Python 3.13.1、SQLite 3.45.3 上验证。调度、证据校验、查询和评测均为自研，无第三方 Agent 框架 |
| 对照方法 | 朴素抽取式 RAG，用 BM25 按关键词相关度选前 4 个片段 | 取相同证据源，固定问题解析和回答方法，考察只看部分材料会漏掉哪些结果 |

#### 看表时常用的缩写

| 论文写法 | 面试时怎么解释 | 注意事项 |
|---|---|---|
| UTS，MPa | 抗拉强度，拉伸时能承受的最大工程应力 | 和屈服强度分列 |
| YS，MPa | 屈服强度，材料开始明显发生永久变形时的应力 | 需要核对论文采用的屈服判据 |
| EL，% | 延伸率，长度相比原来增加的百分比 | 总延伸率、均匀延伸率和不同标距的结果要分清 |
| UCS，MPa | 抗压强度，受压时的强度指标 | 不能替代抗拉强度 |
| HV | 维氏硬度，用压痕反映材料的抗局部变形能力 | 对照试验载荷和保持时间 |

表中的「±」按原文保留。除非作者给出定义，不把它直接当成标准差或置信区间。原料粉末的铝、钒比例也不能当成成品检测值。



<a id="demo"></a>

### 第 4 题追问　现场怎么跑？

建议面试时用 **replay**。它读取先前在线调用得到的模型响应，重新执行校验、写入和查询，不用密钥。第一次运行请用空数据库。已有数据库时，`serve` 会读取已有版本。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite serve --mode replay
```

打开 [本地界面](http://127.0.0.1:8765/)，依次看「知识查询」「强塑性图」「流水线」「对照评测」。散点图上每个点都要求同一试样同时有抗拉强度和延伸率。按 Ctrl+C 停止服务。

| 模式 | 什么时候用 | 对结果的影响 |
|---|---|---|
| `rule`，默认 | 想看纯规则对照 | 不调用模型，适合已支持的中文条件和指标 |
| `replay` | 想在离线现场展示真实的模型协作记录 | 匹配已保存的请求。未录制的新问题，能完整解析时改用本地规则，否则拒答 |
| `llm` | 想重新发起模型请求 | 交互输入密钥，会把指定的公开材料或查询发给智谱。不要输入保密信息。在线结果和消耗可能变化 |

`run` 新建数据版本，已有版本时 `query` 和 `serve` 的模式只决定怎样解释查询。以下命令用于单独建库、查值和测试。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite run --mode replay
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite query "PMC8911846 HT850FC 的抗拉强度是多少？" --mode replay
python -B -X utf8 -m unittest discover -v
```

如需演示复核，用网页中实际的工单编号替换下面的 1。以下命令会写入工单处理记录。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite review --id 1 --decision reject --note "原表为 986 MPa，驳回注入值" --actor reviewer
```

将 `reject` 换为 `reopen` 并填写新理由即可重开。其余启动、日志目录、在线重试与凭据说明见 [README](../README.md)。

<a id="evidence"></a>

## 三、参考数据与核对依据

<a id="examples"></a>

### 现场查询与预期结果

下面的句子可以直接复制到查询框。前两句是多跳查询，只改数字，适合连续演示。界面在没有匹配记录时统一提示「当前证据不足」，所以要结合上一轮结果判断究竟是条件变严，还是某一列没有收录。

| 输入 | 怎么核对结果 |
|---|---|
| 多步热处理后，哪些三态组织试样的 UTS ≥ 1080 MPa 且延伸率 ≥ 15%？ | HLT-H 和 HLT-V 均入选，分别查看每组的两项性能 |
| 多步热处理后，哪些三态组织试样的 UTS ≥ 1090 MPa 且延伸率 ≥ 18%？ | 无匹配行。水平组强度不足，竖直组延伸率不足。这是演示加问，未计入 15 题 |
| PMC8911846 中 850 °C 炉冷和水淬的抗拉强度及延伸率分别是多少？ | 炉冷 986 MPa、13%，水淬 930 MPa、10.4% |
| 哪些原始态抗拉强度存在跨文献差异？ | S8 与 S0-as-build 相差约 13.5%，暂不合并 |
| PMC8509325 的抗压强度如何变化？ | 原始态 1512 MPa，1000 °C 热处理后 1182 MPa |
| PMC8875346 950 °C 退火的屈服强度是多少？ | 证据不足。此组已收录的是抗拉强度和延伸率 |
| PMC8911846 HT850FC 的抗拉强度是多少？ | 986 MPa，查表 3 第 2 行，验证人为错值未写入 |

**模型仲裁也会出错。** 在差异仲裁中，模型称两篇论文的试样数不一致。原文只能确认其中一篇论文的两节表述不一致。系统保留了这条意见供复核，答辩时应说明取向等条件仍需核对，不能用这条意见解释差异。[查看模型意见和原始证据](../reports/glm-checks.json)

<a id="metrics"></a>

### 七项指标的实测结果

下表的规则查询结果取自[纯规则评测](../reports/evaluation.json)，模型调用量与时延另查[智谱运行统计](../reports/glm-attempts.json)。这些数字对应已整理的开发样本。

| 指标 | 已有结果 |
|---|---|
| 证据溯源覆盖率 | 64/64。只证明可追查，不能保证每处解释都正确 |
| 错误写入拦截率 | 1/1。只演练了一种错误 |
| 多跳查询成功率 | 5/5 |
| 知识体增强查询 vs 朴素RAG胜率 | 3/15，20%。区别于知识体自身答对 15/15 |
| 每篇Token成本 | 51,814 ÷ 100 = 518.14。含摘要排程，查询另计。规则和回放新增用量为 0 |
| p95查询延迟 | 本地规则 105 次取第 100 个，5.268 毫秒。在线 20 问取第 19 个，9.370 秒，含等待与重试 |
| 人工复核率（按触发计） | 2/10。同一对试样在两个指标上出现差异。触发工单不等于专家已复核 |

没有独立专家对所有实体、关系和冲突逐条标注，因此暂不报告抽取 F1 和冲突检出率。尤其不能把「已写入的 64 条都有出处」解释成「论文里的所有正确值都已找到」。

### 多 Agent 实验记录

| 面试官可能追问 | 对应记录 |
|---|---|
| 第一次就能抽对多少？ | 25 组中 15 组首次直接通过，仅整理列序和重复单位后累计 17 组通过。另 8 组需要重抽。最终发布 25 组、64 条性能记录 |
| 模型复核起了多大作用？ | 本地检查通过后，语义复核对 25 组均给出接受。本次没有额外拦截，仍需独立盲测 |
| 用了哪些模型？ | `glm-4.7-flash` 提议了最终记录中的 42 条，`glm-4-flash-250414` 提议 22 条。第二备选 `glm-4.6v-flash` 未参与本次正式建库 |
| 为什么报告里也能看到 54.65 Token/篇？ | 最后一次续跑复用了先前的响应，本次建库只新增 5,465 Token，摊到 100 篇就是 54.65。它与完整建库的 518.14 使用不同分子 |
| 失败和重试算了吗？ | 六轮开发共 201 次在线尝试，其中含 79 次接口重试。120 次返回可解析结果，已报告 72,366 Token。另有 81 次失败未报告用量，不能按已知零消耗处理。接口重试与读错数后重新抽取分开记录 |

[最终轮模型与提示词原文](../reports/glm-calls.jsonl) · [前五轮历史](../reports/glm-history.jsonl) · [错误与复核事件](../reports/glm-events.jsonl) · [入库事实](../reports/glm-facts.json) · [查询路线及评测](../reports/glm-evaluation.json) · [用量复算与失败分析](glm.md)

<details>
<summary>怎样核对拦截记录和重试成本？</summary>

1. 在模型事件中搜索 `PMC10648098/HLT-H`，第 58–65 号事件记录了误读、重试和正确写入。
2. 在[故障报告](../reports/glm-checks.json)搜索 `blocked`，比较 `before` 和 `after`。两者是正式事实内容的校验值。工单和错误日志按预期增加，已接收的事实未发生变化。
3. 在仓库根目录执行 `python -B -X utf8 -m tools.audit_glm`，按请求与响应匹配已记录的用量。早期[单行测试](../reports/glm-probe.json)的 304 Token 和[第二备选测试](../reports/glm-standby.jsonl)不计入上述六轮实验。
4. 执行 `python -B -X utf8 -m unittest discover -v`，核对无网回放、正常与注入版本比较、签名、权限、回滚和接口等测试。

</details>

<a id="pairs"></a>

### 15 道题的成对结果

两边使用相同的 100 个摘要片段和 25 个试样片段，同样先处理题目里明确指定的论文编号。朴素 RAG 用 BM25 排序取前 4 个片段，再按原列提取答案。知识体从本版全部通过验证的记录中筛选。两边共用规则解析器和回答模板。这个对照衡量检索范围带来的差别，没有单独比较两种大模型。

[评分程序](../matkg/benchmark.py)逐题检查试样、指标、原始值、单位和定位。漏答、多答或错答都算错。没有可支持的值时，返回空结果才通过。只有一方答对就记这一方胜。下表的 12 个平局都是双方答对，含 3 道拒答题。

| 题 | 问题原文 | 参考值或判断 | 结果和原因 |
|---:|---|---|---|
| 1 | PMC8911846 HT850FC 的抗拉强度是多少？ | 986 MPa | 平局。双方定位到表 3 同一行 |
| 2 | PMC10648098 AF-V 的屈服强度是多少？ | 1400 ± 8 MPa | 平局。均保留 V 取向 |
| 3 | PMC6356939 去应力后的硬度是多少？ | 390 ± 18 HV | 平局。均选中去应力行 |
| 4 | PMC12347111 热等静压后的延伸率是多少？ | 16.3% | 平局。均命中正文报告值 |
| 5 | PMC8911846 中 850 °C 炉冷和水淬的抗拉强度分别是多少？ | 986、930 MPa | 平局。两条都被找到 |
| 6 | PMC8509325 的抗压强度如何变化？ | 原始态 1512、热处理 1182 MPa | 平局。均按 UCS 返回 |
| 7 | PMC8875346 中延伸率最高的试样是哪个？ | 950 °C 组 14 ± 0.1% | 平局。最高值在前四段中 |
| 8 | 多步热处理后，哪些三态组织试样的 UTS ≥ 1080 MPa 且延伸率 ≥ 15%？ | HLT-H、HLT-V 各两项 | 平局。两个状态都被找到并满足阈值 |
| 9 | 含马氏体的原始态试样中，哪一个屈服强度最高？ | AF-V，1400 ± 8 MPa | 知识体胜。前四段漏了 AF-V，RAG 把 AF-H 的 1265 ± 5 MPa 当作最高值 |
| 10 | 哪些试样 UTS ≥ 1100 MPa 且延伸率 ≥ 7%？ | AF-H、SLM-printed、As-printed | 知识体胜。前四段都来自同一篇，RAG 漏掉两组共四个值 |
| 11 | 片层组织且炉冷的试样里，哪些抗拉强度低于 900 MPa？ | S4-1000、HT1020FC | 平局。均匹配两篇来源 |
| 12 | 原始态试样的抗拉强度低于 950 MPa 的有哪些？ | S5、S8、S0-as-build | 知识体胜。基线只找到 S0-as-build |
| 13 | PMC8875346 950 °C 退火的屈服强度是多少？ | 该行未收录屈服强度 | 平局。均未把抗拉强度当成屈服强度 |
| 14 | PMC8509325 的抗拉强度是多少？ | 证据不足 | 平局。均未把抗压强度当成抗拉强度 |
| 15 | PMC8911846 的疲劳寿命是多少？ | 超出支持范围 | 平局。双方共用的问题解析器拒答，这题无法区分检索器 |

把检索窗口从 1 个片段扩大到 4、8、全部 125 个片段，朴素 RAG 分别答对 5、12、13、15 道。这个对照使用了人工整理过的试样输入，开发者也见过这些题目。换新论文后能否保持表现，需要按第 5 题的方案再测。

[问题和参考答案](../data/cases.json) · [双方原始输出、证据和召回片段](../reports/evaluation.json) · [规则查询示例](../reports/examples.json) · [规则日志](../reports/events.jsonl) · [规则拦截记录](../reports/checks.json)

### 文献是怎样选出来的？

2026 年 12 月 17 日，[OpenAlex](https://api.openalex.org/works) 检索返回 313 条候选。读取前两页，每页 100 条，另加按主题查到的 PMC 论文。要求有可读取的开放 XML、唯一 DOI，摘要同时命中材料和工艺。排除只研究电子束工艺等不符合范围的文章。含对照组的论文可以入选，但提取性能时只取目标组。

- **100 篇的构成**　2014–2026 年发表，优先用电子出版年。研究论文 96 篇、数据论文 2 篇、综述 2 篇。样本偏向有公开结构化全文的英文期刊。
- **摘要索引**　共 928 处词项定位。100 篇命中工艺、88 篇命中组织、86 篇命中性能、36 篇命中研究方法、29 篇命中带单位的数值线索。各类有重叠。
- **是否含力学性能表**　检查表头、行名、题注和数值，包含对照组或综述中的力学性能表。40 篇命中，60 篇在主文及浮动表中未检出。仅有成分、工艺、孔隙率、粗糙度或残余应力表不计。图和外部补充材料不在统计内。
- **抽取难度**　混合材料或工艺、综述、表格待确认优先标高。其他文献中，有性能表且摘要提到抗拉强度、屈服强度或硬度的标低，其余标中。高 10 篇、中 70 篇、低 20 篇。用于安排处理顺序，未经两名专家独立核对。

<details>
<summary>原检索式、公开数据和重新核对文献的方法</summary>

```text
(Ti6Al4V OR "Ti-6Al-4V") AND
(LPBF OR SLM OR "selective laser melting" OR "laser powder bed fusion"
 OR "selective laser melted" OR "L-PBF")
```

使用 [固定编号](../data/selection.txt) 避免搜索排序变化。[摘要索引](../data/papers.json)保留来源、摘要校验值及词项位置。位置从 0 起算，以合并空白后的摘要字符为准，包含起始位置，不包含结束位置。同一概念只保留第一次命中。

以下第一步需要联网。缓存位于仓库旁的 `../multi_agent_material-local/.work/`。后两步分别核对深度证据和全部冻结数据。演示包不含 PDF、完整 XML 或整篇摘要。

```bash
python -B -X utf8 tools/collect.py frozen
python -B -X utf8 tools/verify_sources.py
python -B -X utf8 -m tools.freeze
```

[采集脚本](../tools/collect.py) · [性能表判定](../tools/tables.py) · [数据冻结和人工修正](../tools/freeze.py) · [粉末成分定位](../tools/composition.py)

</details>

<a id="deep"></a>

### 10 篇深度论文的证据位置

7 篇从粉末表中取到铝、钒含量，3 篇只核实到牌号。25 组共 64 条性能记录，包含 23 条抗拉强度、15 条屈服强度、21 条延伸率、3 条硬度和 2 条抗压强度。强塑性图中同时有抗拉强度和延伸率的 21 组来自 8 篇论文。

| 来源及性能位置 | 状态数 | 性能记录数 | 取数时需要核对什么 |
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

<a id="catalog"></a>

### 100 篇文献清单

前 10 篇为深度样本，其余 90 篇完成摘要结构化。点击 PMC 编号可读原文。[下载 CSV](../data/catalog.csv) 可按年份、难度和表格标记筛选，还能查看逐篇判定依据与摘要词项。

<details>
<summary>展开全部 100 篇文献</summary>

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

</details>
