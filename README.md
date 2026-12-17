# LPBF Ti-6Al-4V 文献知识体与多 Agent Demo

[面试题与五题回答](docs/answers.md) · [智谱实测与失败分析](docs/glm.md) · [100 篇文献清单](data/catalog.csv) · [逐题比较](reports/glm-evaluation.json)

100 篇公开文献完成元数据和摘要概念索引。10 篇另有证据定位、25 个试样状态与 64 条可回读的性能记录。深抽从整理过的表头、单元格和短证据开始。仓库不分发论文 PDF、完整摘要或正文。

默认运行目录位于仓库旁的 `<仓库目录名>-local/`，需要有父目录写权限。下文以克隆目录 `multi_agent_material` 为例。若目录改名，请相应调整显式路径。公开实验数据位于仓库内的 `reports/`。

## 面试现场，离线回放

使用 Python 3.10+ 和现代浏览器，标准库即可。在仓库根目录执行下列命令，不需要密钥。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite serve --mode replay
```

打开 [本地界面](http://127.0.0.1:8765/)。端口被占用时加 `--port 8766`。首次启动在空库上回放真实请求的结构化响应，重新执行校验、故障注入、写入和评测。已有快照时直接读取。Ctrl+C 停止。

1. 在「知识查询」中选择多步热处理、三态组织、UTS ≥ 1080 MPa 且延伸率 ≥ 15% 的问题。展开 HLT-H 与 HLT-V 的证据，确认两项性能来自同一试样。
2. 打开「流水线」，查找 `mismatch` 和 `blocked`。前者能看到模型把 1089 ± 8 误读成 1081，后者是主动将 986 改成 1086 的故障注入。
3. 查看主备模型、语义复核和差异仲裁，再到评测页查看模型规划、规则回退和拒答各占多少。回放新增用量为零，原始在线用量见[实验统计](reports/glm-attempts.json)。

也可以分步运行。第二条命令返回 `PMC8911846/HT850FC/UTS`、986 MPa 和表 3 第 2 行的定位。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite run --mode replay
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/showcase.sqlite query "PMC8911846 HT850FC 的抗拉强度是多少？" --mode replay
```

## 同一把智谱密钥在线运行

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/online.sqlite run --mode llm --out ../multi_agent_material-local/build/online-01
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/online.sqlite serve --mode llm
```

每次启动在线命令都必须在交互终端手动输入一次密钥，输入时不回显。服务重启、续跑和单行测试都需要重新输入。同一进程内的 Agent、重试和备选模型共用本次输入。不要将密钥写入源码、命令行、网页或发给面试官。若密钥曾在聊天中明文出现，请先轮换。所有角色共用同一客户端，主模型 `glm-4.7-flash` 繁忙时依次尝试 `glm-4-flash-250414`、`glm-4.6v-flash`。只允许这三个模型。运行前核对[智谱定价](https://docs.bigmodel.cn/cn/guide/start/pricing)和账户状态。

在线建库会发送公开题名、摘要词项、选定单元格、短证据、候选和公开评测问题。在线网页在手动提交查询时将问题与词表发往智谱，请勿提交保密信息。交互日志 `../multi_agent_material-local/build/glm-queries.jsonl` 仅保存问题哈希、模型、耗时、用量等元数据。公开实验的完整提示、结构化输出及重试记录在指定输出目录的 `glm-calls.jsonl`。每次建库使用新输出目录，失败后可按输入指纹续跑。

```bash
python -B -X utf8 demo.py --db ../multi_agent_material-local/build/online.sqlite run --mode llm --out ../multi_agent_material-local/build/online-02 --resume ../multi_agent_material-local/build/online-01/glm-calls.jsonl
```

`run` 决定快照构建方式。已有快照时，`serve` 和 `query` 的 `--mode` 只影响查询规划。可用 `--version 1` 查看指定快照。`replay` 从不联网，遇到未录制的新问题，只在规则能完整识别条件时回退，否则拒答。在线模式收到授权或额度错误时不尝试别的模型。

## 纯规则基线和其他入口

```bash
python -B -X utf8 demo.py run
python -B -X utf8 demo.py serve
python -B -X utf8 demo.py query "哪些原始态抗拉强度存在跨文献差异？"
```

省略 `--mode` 默认使用 `rule`。每次构建追加 SQLite 快照。默认规则输出为 `../multi_agent_material-local/build/v版本号/`，含 `events.jsonl`、`checks.json`、`facts.json`、`examples.json` 与 `evaluation.json`。复核命令和余下文献扩展路径见[五题回答](docs/answers.md#q4)。单行在线连通测试可运行 `python -B -X utf8 -m matkg.glm_probe`，追加 `--model glm-4.6v-flash` 可仅测试第二备选一次。指定模型时可加 `--attempts 3` 限制在该模型内尝试最多 3 次，日志位于 `../multi_agent_material-local/build/模型名/`。第二备选在历史探针中连续返回繁忙，详见[实测限制](docs/glm.md)。

## GitHub 公开前检查

- [`.gitignore`](.gitignore) 忽略本地数据库、运行日志、下载的论文、Python 缓存、ZIP 和 `.env` 文件。`reports/` 中的公开实验记录仍随源码发布。已跟踪文件不会因新增忽略规则而自动移除。
- 在线运行每次启动都需要手动输入密钥。程序不从环境变量或文件读取密钥，无法隐藏输入时会停止。
- 在仓库根目录运行 `python -B -X utf8 -m tools.check_public`。它检查 Git 可见的工作区文件和索引中的实际内容，只报告路径与数量。提交前可再次运行。检查覆盖常见智谱密钥和 Bearer 形式，不能排除所有秘密，也不扫描历史提交或远端。
- `reports/` 含可公开的固定实验材料。打包脚本仅收录该目录中明确列出的报告。Git 发布和 ZIP 打包使用不同的文件清单。请把个人试验结果留在 `../multi_agent_material-local/build/`，避免将自定义输出目录加入 Git。
- 旧版交互日志可能保留请求正文。升级不会改写已有文件，请勿分享本地日志。若凭据已经公开，请先在供应商控制台吊销并更换。

## 测试与打包

```bash
python -B -X utf8 -m unittest discover -v
python -B -X utf8 -m tools.audit_glm
python -B -X utf8 tools/package.py
```

打包脚本生成 `../multi_agent_material-local/build/LPBF-Ti64-Demo.zip`，在独立临时目录解压，检查纯规则基线、模型离线回放和自动化测试。`../multi_agent_material-local/build/`、本地数据库、凭据和原文缓存均不入包。
