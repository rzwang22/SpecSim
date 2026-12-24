# E024 复核入口

先看[中文报告](../../reports/E024.md)、[任务](../../docs/tasks/SpecSim-E024.md)、[设计](../../docs/design/E024.md)、[验证设计](../../docs/design/E024-D.md) 与 [预注册协议](../../experiments/E024/plan.json)。全部命令在完整 Git 检出根目录运行，需要 Bash、Git、uv。首次安装需可获取 CPython 3.12.13 和锁定的依赖。已有缓存可加 UV_OFFLINE=1。常规路径不加载模型。

```bash
bash experiments/E024/reproduce.sh case
bash experiments/E024/reproduce.sh current
bash experiments/E024/reproduce.sh red
bash experiments/E024/reproduce.sh history
```

- `case` 快速验证 A0、历史原件、拟合、Q、顺序、组合符号、代表场、主量和交付索引。下载的单目录源码包缺少受信 Git 对象，不能用于此入口。
- `current` 启动两套隔离检出与锁定环境，在 51503、92761 下执行所有测试与重建，对比整个业务目录。输出首行给出临时根，查看两份日志及 `51503/data` 和 `92761/data`。两次执行均无模型推理。
- `red` 逐一回到 E024 的红测提交比对失败和通过 ID，再在 E023 基线回放其历史红测。`history` 从基线重建原 8576 个对象，再将本轮严格归档检查用于 E023 原件和重生的派生表。每个入口都使用新目录。
- `bash experiments/E024/reproduce.sh prepare` 只装无权重环境。运行 `bash experiments/E024/reproduce.sh post results/E024/cpu` 演示新来源语义，目录和清单分离，输出的 source 为 new。真正的封存核查在 current，独立端还可用锁定 Python 执行 `python -S -m experiments.E024.audit results/E024/cpu PATH_TO_POST`，第二个路径只包含原后处理四张 gzip 和 summary.json。后加 TSV 展示文件须另放。
- 仅在研究者明确要求一次**全新**采集时，才使用 `bash experiments/E024/reproduce.sh bench NEW_CPU_DIR`。指定从未存在的真实路径，要求同机、单线程、固定模型缓存与环境。每次运行独立记录版本，不能覆盖、替换或补充本次正式样本。权重位于本机 SpecSim E012 缓存，检查点哈希随预注册提供。

## 审计链

[旧三例](old.txt) · [八会话伪版本](forged.txt) · [A0 与 E023 兼容](compat.txt) · [红测 SHA](red.txt) · [逐阶段复演](replay-red.txt) · [历史 ID 摘要](base-ids.txt) · [采集](bench.txt) · [完整复跑](repeat.txt) · [训练隔离](isolation.txt) · [稳定文件哈希](business.json) · [交付索引](delivery.json)。前后清单按阶段名加 `-before.txt`、`-errors.txt`、`-after.txt` 追溯。交付索引只排除自身，集合摘要为原始文件 SHA-256 字典按键排序、无空格 UTF-8 JSON 的 SHA-256。

## 单位与文件

- [训练](training.json) 的 rows.w 依次为 I、L、H、R 的历史整流均值，grid 三列为阈值、IT 数和目标 ns，p 为原报价差。分数字符串均为精确有理数，可由 Python fractions.Fraction 解析。[报价](forecast.json) 以刻度计，每个 totals 为 D1、V、排空和。按 s 从 1 起，[计划](schedule.gz) 为每会话一行，含 4 块、6 张表、85 键校准顺序与实际场次表。[可读顺序](order.tsv) 的 first 和 mirror 依次执行。
- [引擎索引](index.gz) 每行依次为会话、流、角色、压缩原件摘要、事件摘要、注册摘要、单次读表、事件数、工作数、D1 数、V 数、刻度。每个完整文件含 lookup、raw、record，见[八个代表场](events)，其余由 current 重建到 sim/raw。源请求来自 [E019](../E019/trace.gz)。
- [封存清单](acquisition.json) 绑定 [CPU 6 个会话](cpu)。每个 s 目录有 launch、env、warm、end 和四个以块号命名的 gzip。launch 载明版本、计划、原始空读窗口，块含校准、分母、全部尝试与真实返回、入批、位置、交付、物理键和时钟。窗口为墙、线程、进程、进程、线程、墙，单位 ns。只有 0、1 为正式镜像。除普通 JSON 和 TSV 外均为 gzip 压缩的 JSONL。
- [结果](summary.json) 的 W 按 I、L、H、C、T、Q 排列。[会话](sessions.tsv) 中 half1、half2 分别是镜像 0 和 1，omit 排除对应会话。[价格](prices.gz) 每行是会话、块、尝试、实际序号、流、臂、镜像、动作、分母、全表摘要、整流墙钟、费用组成。[逐流](flows.tsv) 动作按六会话排列，调用数是 12 次之和，耗时取 12 次均值。[分解](pairs.tsv) 的 same、diff 是贡献和，角色减 T，计数按流会话，X_IT_only 和 T_IT_only 标识分歧方向。
- [个体](requests.gz) 每行先给出会话、块、流、镜像、请求、源 ID，再给六臂的实际动作与相对指定到达的刻度。逐位数组可由原始块的 commit 复原。[时延](harm.tsv)、[违约](deadlines.tsv)、[单位置交换](exchange.tsv)、[源重复](sources.tsv)、[反例](extremes.json)、[数值差异](differences.gz) 对照阅读。差异按会话、块、流、臂、镜像、层级、轮次、请求、实得、参考排列。
- 全量工作文件由 current 重生到 measured/work.gz。行序为会话、块、流、臂、镜像、轮次、阶段、键、人数、宽度、桶、报价、total、forward、read、三时钟差向量、可匹配镜像的 total。保留原始窗口，不另发布全量重复工作表。
