# E023 数据与复现索引

[正式报告](../../reports/E023.md) · [任务书](../../docs/tasks/SpecSim-E023.md) · [事前设计](../../docs/design/E023.md) · [核验方案](../../docs/design/E023-D.md) · [源码](../../experiments/E023) · [冻结协议](../../experiments/E023/plan.json)

## 最短核验

使用含完整 Git 历史的干净检出，安装 uv 后从根目录运行。首次 prepare 取得 CPython 3.12.13 和锁定的无模型依赖。其余冻结复跑离线运行。每次命令打印新的临时输出路径。避免在未保留历史的源代码 ZIP 中运行。

```bash
bash experiments/E023/reproduce.sh prepare
bash experiments/E023/reproduce.sh case
```

| 入口 | 范围 |
| --- | --- |
| `bash experiments/E023/reproduce.sh current` | 两个干净检出，两套新环境，种子 51503/92761，警告视为错误，全量测试、旧 ID 与摘要、原引擎全枚举、独立参考、CPU 证据和完整业务比字节 |
| `bash experiments/E023/reproduce.sh red` | 分别检出失败提交，要求 pytest 退出码 1 且每项身份及结果与记录相同 |
| `bash experiments/E023/reproduce.sh history` | 从 E022 原始 Git 对象重建，复核历史出口并分别运行尾行攻击 |
| `bash experiments/E023/reproduce.sh post "$NEW_CPU"` | 对 s1 至 s8 的新采集独立后处理，失败看新目录的 summary.json |
| `bash experiments/E023/reproduce.sh bench` | 另开八个进程依序做全新硬件观测，随后用 post 同样核验。无需为复现冻结证据重测 |
| `python -S -m experiments.E023.audit results/E023/cpu "$OUTPUT/51503/data/measured" --formal` | 对 current 打印的 OUTPUT 下指定目录，仅用标准库复核全部业务语义 |
| `python -S -m experiments.E023.receipt` | 从正式 SHA 核对全键交付、预注册、历史、机读表和报告 |

新计时需要相同 CPU 条件、[锁定依赖](../../experiments/E012/collect.lock)和 [E012 固定检查点](../../experiments/E012/plan.json)。默认缓存 ~/.cache/specsim-e012，或设置 SPECSIM_MODEL_CACHE。只有准备另一次实测且缺文件时才从原公开来源填充。缓存加载和补全均验证每个文件的 SHA-256。不要同时运行测试或其他采集。新结果不覆盖本轮归档。

```bash
python3 -c 'from pathlib import Path; import os; from experiments.E012.capture import files; files(Path(os.getenv("SPECSIM_MODEL_CACHE", str(Path.home()/".cache/specsim-e012"))), download=True)'
bash experiments/E023/reproduce.sh bench
```

## 读数路径

- [delivery.json](delivery.json) 含从受审基线到交付的完整变更摘要，只排除自身。另有 [business.json](business.json) 的 8576 项重生文件清单和 [acquisition.json](acquisition.json) 的 64 项原始会话清单。原实验协议、计时代码和分析函数按 [Git 冻结证据](frozen.txt) 检查。
- [enumeration.gz](enumeration.gz) 每行依次为四位流、I、L、差值。差值依次为 D1 增量、V 增量、预测差、P 规则、V 次数规则、常价规则。每条路径含形状分布、候选和接受数、费用、路径及原始文件哈希。两个核心案例 [events](events) 含事件与登记。重生的 enumerated/raw/ 有全部 8192 份。
- [omega.txt](omega.txt) 只按调用差选样。[forecast.json](forecast.json) 记录四个映射，[roles.gz](roles.gz) 绑定模拟入口、费用投影和原始记录摘要。sim/roles/ 有全部 368 份新执行。[examples.tsv](examples.tsv) 是手算对照，[rounds.tsv](rounds.tsv) 为五例逐轮实测均值。后者的 D1_ns、V_ns 只计相同键，n 是实际计入次数。
- [schedule.gz](schedule.gz) 为会话、臂表、预热、逐块顺序与校准键的完整冻结输入。[order.tsv](order.tsv) 按原始运行顺位展示，0 起算。[cpu](cpu) 每会话独立目录，launch、env、warm、四块原始计时与 end。每块按时间顺序记录校准与四臂整流，含入口、来源、前缀关联、物理键、实际 D1/V 返回、交付、wall/thread/process 窗口。活动窗口的六元素为依次开 wall、thread、process，再倒序关闭。
- [summary.json](summary.json) 含原始精确分数、全部指标、遗漏敏感度、时钟和工作分解。C 的次序都是 I/L/H/R。分数字符串可交给 Python fractions.Fraction。策略总时长是 ns，模拟价格与逐人时限是刻度。[flows.tsv](flows.tsv) 的 error 为实测 L−I 减换算后 P。[sessions.tsv](sessions.tsv)、[exposure.tsv](exposure.tsv) 为组别、两半与来源暴露。
- 使用 `python -m experiments.E023.reporting` 从价格原始表独立复算主指标。手工传行使用 `experiments.E023.reporting.pooled(source)`，可传一次性迭代器。预注册内部 `analysis.primary` 需可重复遍历的完整列表，调用端需保留该约束。[反例](one-shot-before.txt)及[双种子结果](one-shot-after.txt)可复查。
- [prices.gz](prices.gz) 是全键绑定的计时主表。[matched.gz](matched.gz) 按 s、块、流、镜像列出 H 与 R 各自角色、同动作固定臂、两个墙钟、差、同键与同选择标记。[errors.gz](errors.gz) 每行依次为会话、块、流、臂、镜像、类型、轮、请求、实得、冻结值。[order.gz](order.gz) 为实跑位置与费用分项，[position.tsv](position.tsv) 给出前驱、镜像、接缝及顺位的描述性均值，避免由不同内容混合推断位置因果。
- [individual.tsv](individual.tsv) 汇总 H 相对各臂的分组损益，正时延差为受损。[individual.gz](individual.gz) 给出完整精确值、最差实例及计数。另从 current 的 measured/requests.gz 读取逐次 [会话,块,流,镜像,请求,源] 和四臂规则及逐位时限。measured/work.gz 每行依次为会话、块、流、臂、镜像、轮、阶段、键、成员数、宽度、档、价格、total、forward、read、五项钟差、同历史镜像 total。五项依次为 wall、thread、process、wall−thread、process−thread。
- [红测复演](reverified-red.txt) 中每个阶段名对应同目录的阶段名加 -before.txt、-errors.txt、-after.txt。另见 [A0 兼容出口](gate.txt)、[首次导出差异](difference.txt)、[独立核验](independent.txt)和[复跑](verification.txt)。完整临时轨迹、测试日志、缓存、权重和审查私件不入库。
