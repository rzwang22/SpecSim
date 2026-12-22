# E022 证据索引

[研究报告](../../reports/E022.md) · [任务书原文](../../docs/tasks/SpecSim-E022.md) · [预注册](../../docs/design/E022.md) · [独立验收预期](../../docs/design/E022-D.md) · [实验源码](../../experiments/E022) · [复跑脚本](../../experiments/E022/reproduce.sh)

## 版本与核对

| 用途 | 不随分支移动的 Git 对象 |
|---|---|
| 起点与受审基线 | [81b5e85bd1000fc51bb75b0d865bb22401a355cf](https://github.com/rzwang22/SpecSim/commit/81b5e85bd1000fc51bb75b0d865bb22401a355cf) |
| 冻结、实际运行和主表计算代码 | [56fe005d959fe14b10ef38fa2e057518cde60bb3](https://github.com/rzwang22/SpecSim/commit/56fe005d959fe14b10ef38fa2e057518cde60bb3) |
| 原始 CPU 证据与冻结分析结果 | [9654fbc39580699f360c1c7c277c053690658743](https://github.com/rzwang22/SpecSim/commit/9654fbc39580699f360c1c7c277c053690658743) |
| 完整产数与双环境核验代码 | [2028bad07ce741e48487ffdba0ff48a3706876ba](https://github.com/rzwang22/SpecSim/commit/2028bad07ce741e48487ffdba0ff48a3706876ba) |

[冻结前远端回执](frozen.txt) · [协议和输入散列](../../experiments/E022/plan.json) · [统计与验收程序散列](../../experiments/E022/registration.json) · [采集清单](acquisition.json) · [业务 SHA-256](business.json) · [交付清单](delivery.json) · [双环境记录](verified.txt)

## 最短复现

使用带 Git 历史的完整检出和 uv，从仓库根目录执行。prepare 准备 CPython 3.12.13 与锁定包缓存，case、red、current 只取本地缓存。每次打印独立输出目录。

```bash
bash experiments/E022/reproduce.sh prepare
bash experiments/E022/reproduce.sh case
```

case 运行 E022 测试、核对 E021 证据、重建历史锚点和本轮全部 493 个业务对象。current 在两套新检出、新环境中运行全量测试，复核旧测试 ID、冻结计划、E021 重建、E022 重建及两份目录的逐文件比对。red 逐个检出各阶段失败版本并比对失败和通过的节点 ID，另外实际调用旧接口。post 用同一套程序接收没有归档摘要的复测数据，仍需语义与独立输入核查。case、red、current、post 都不加载模型。

```bash
bash experiments/E022/reproduce.sh current
bash experiments/E022/reproduce.sh red
bash experiments/E022/reproduce.sh post results/E022/cpu
```

仅需要全新计时时另用 `bash experiments/E022/reproduce.sh bench`。要求 [原检查点](../../experiments/E019/plan.json) 和 [采集依赖锁](../../experiments/E012/collect.lock)，默认缓存 `~/.cache/specsim-e012`，可设 `SPECSIM_MODEL_CACHE`。先按 E012 准备权重。干净检出，新目录七个顺序进程，不并发下载、构建和测试。重测不覆盖正式数据，新时间不要求复刻原纳秒。以记录中的 revision 和 tree 区分运行版本。

## 从问题到文件

- [旧版复现](old.txt)、[分阶段失败提交](red-commits.txt)、[失败检出复核](red-verified.txt)、[A0 兼容回执](compat.txt)、[历史 ID](base-ids.txt)。每阶段 `*-before.txt`、`*-errors.txt`、`*-after.txt` 保留原失败、异常和通过节点。实现期间的额外发现见 [C 夹具](c-fixture.txt)、[D 类型](d-check.txt)。
- [P 逐流报价](prices.tsv)、[完整 P](forecast.gz)、[E020 与 E021 的固定臂组合](history.gz)、[手算复核](anchors.txt)、[七组表与流顺序](order.tsv)、[逐场及逐键计划](../../experiments/E022/schedule.gz)。压缩 JSONL 用 UTF-8，分数用十进制整数字符串或 `分子/分母`。
- [仿真索引](simulation.gz) 含身份、入口回执、刻度、事件与登记数量、逻辑及原始文件摘要。[五场完整轨迹](events)含 [N03 H](events/N03-H.gz) 和 [相同配置的 Q](events/N03-Q22031.gz)，以及 [N06 I](events/N06-I.gz)、[N06 L](events/N06-L.gz)。运行 case 后在 data/raw 下取得完整 472 场。
- [CPU 原始证据](cpu) 每进程一个 s1 至 s7 目录。launch.gz 有 PID、版本、时钟和空读，env.gz 为环境，warm.gz 为预热，块号文件为 cal、den、freeze 和 64 场独立 runs，end.gz 为尝试回执。uid 四元组标明会话、块、尝试和序号。entry、window、forwards 均为 ns。roles 为 I/L/H/Q，chosen 为 IT/L。另见[第一个负块](cpu/s1/22003.gz)、[最慢 V](cpu/s1/22004.gz)、[受损请求](cpu/s3/22019.gz)、[同配块](cpu/s4/22031.gz)。
- [主指标](summary.json)、[逐块恒等式](blocks.json)、[镜像平均配对](paired.tsv)、[同半对齐与工作组成差](matched.gz)、[时钟](clocks.json)、[位置和先后](order.json)、[数值差异](deviations.gz)、[独立复算](independent.txt)。同动作和异动作贡献均除以 56。按单元均值改用对应单元数。Q−H 正为 H 节省，L−I 正为 L 更慢。
- [工作开销](cost.tsv) 的 factor 已乘入各数，global 与各 k 为八流合计，其他为每流均值。calls 为调用次数，heads 为填充行数，时间均为 ns。[逐组原始均值](cost.json)、[物理键次数](physical.tsv) 以实际两半合计的调用次数列四臂，N 及 k 各自分组。可重生 data/post/work.gz 和 mirror.gz，分别列每项物理输入和有向镜像替换。
- [个人统计](people.tsv) 每个对照均以 H 为评价对象，三元格依次为改善、持平、恶化。[原始配对](requests.gz) 为每行 `[[块,请求,半段], 各臂]`，每臂含实际规则、等待、TTFT、响应、到达相对逐位交付及两套首次违约位、逾期位数、峰值。刻度按块分母精确换算。[逐人汇总](harm.json) 同时提供人次和唯一 ID，救回与新增分列。

## 覆核层次

新数据和正式数据共用 [post](../../experiments/E022/post.py)。正式路径额外比对可信摘要。生产端 [reader](../../experiments/E022/reader.py) 通过原 wall.flow 核对记录。另在禁用 site-packages 的进程运行 [oracle](../../experiments/E022/oracle.py)、[independent](../../experiments/E022/independent.py) 和 [audit](../../experiments/E022/audit.py)，从公开输入、模型返回和时刻独立复算。两端共享 JSON、常数和格式断言。模拟路径另核对真实事件与登记。冻结记录的完整性不延伸到从未落盘的操作。

根 README 在 E021 交付摘要之内，沿用受审版本。固定检出时发现的导航变动见[首次失败](checkout-before.txt)，恢复原字节后[重新通过](checkout-after.txt)。当前文件是 E022 独立入口。
