# E019 证据索引

[中文报告](../../reports/E019.md) · [设计和手算](../../docs/design/E019.md) · [任务原文](../../docs/tasks/SpecSim-E019.md) · [冻结配置](../../experiments/E019/plan.json) · [源码](../../experiments/E019) · [阶段 SHA、命令与证据摘要](delivery.json) · [业务对象清单](index.json)

## 从固定版本复现

用有完整相关 Git 对象的检出，根目录运行。需要 Git、Bash 和 uv。prepare 为首次缓存锁定环境。case 与 current 离线运行，不导入模型。每次使用新的临时目录，输出目录在首行。

```bash
bash experiments/E019/reproduce.sh prepare
bash experiments/E019/reproduce.sh case
bash experiments/E019/reproduce.sh current
uv run --no-project --offline --python 3.12.13 python -S -m experiments.E019.evidence check
```

- case 核对 A0、一次替换、750 总差、1700 单流、旧 AR 缺口和 N01 三臂，复核样本与 8 条代表轨迹。
- current 从 HEAD 克隆两次，检查冻结文件和原始断言，分别跑全测试与全量重建，验证每场独立参考、纯事件重放、实际注册和派生表，校验发布清单后逐字节比较。若失败，查看临时目录内对应种子的 tests.log 与 rebuild.log。两个 formal 目录只在校验通过后发布。独立重查在 Python 3.12.13 根目录运行 `python -S -m experiments.E019.event_check "$formal"` 和 `python -S -m experiments.E019.audit "$formal"`。
- `bash experiments/E019/red.sh` 在五个红测提交的独立临时树核对失败与通过 ID。[红测重演](red.txt) 和 [双环境记录](dual.txt) 保留短证据。A0 对比 [old](old.txt) 和 [new](new.txt)，各阶段文件名为小写阶段号加 -before、-errors、-after。历史完整重生见 [compat](compat.txt)，需要重做时先执行 `uv venv --python 3.12.13 /tmp/specsim-e019-history`，激活这个独立新环境并运行 `uv pip install --require-hashes -r requirements.lock` 和 `bash experiments/E019/compat.sh`。请选用未占用的临时目录。
- 可选 `bash experiments/E019/reproduce.sh collect` 重新取得新提示整数轨迹，`bash experiments/E019/reproduce.sh bench` 以已冻结输入另行计时。两者使用 [采集依赖](../../experiments/E012/collect.lock)。默认缓存 ~/.cache/specsim-e012，可设 SPECSIM_MODEL_CACHE，设 SPECSIM_FETCH=1 才下载缺少的固定文件。每次写到新目录。新测量不覆盖已发布快照，普通复现始终读取冻结数据。

## 证据怎么读

[streams.tsv](streams.tsv) 逐流方向、严格反向数、并列集合与稳定性。[totals.tsv](totals.tsv) 排空、两种时延总额、达标数、均值与最近秩 P95。[deployment.tsv](deployment.tsv) 按目标独立选择，uniform、local、space、total 依次为统一损失、逐流损失、逐流先知空间、统一相对逐流先知总损失，每组列出总额、平均和相对值。[people.tsv](people.tsv) 每行按左臂减右臂，给出最早 V 路径分歧轮、达标变化、受损与救回 ID 和变慢人。首个模式差可对照 cases 中的 actions。AS 代表原价旧组，CS 同批重测旧组，CN 同批新组。块 0 为 P，列 1 至 3 按 18001…18003 或 19001…19003 定序。

压缩文件均为 UTF-8 gzip JSONL。每场 ID 顺序为流、臂、块、切换费、替换范围、标签。块 0 不替换，R 替换 D1 和 V，D 或 V 只换其中一种。reset 的首位索引对应三组见证，次位为独立重置序号。每次从零开工。每阶段 index.gz 每行依次为场景 ID、事件数、注册数、单场文件摘要、注册摘要、统计摘要。cases.gz、jobs.gz、switch.gz 为 [场景 ID, 内容]。jobs 记录轮、阶段、物理键、起点、实付。switch 记录轮、W 前时刻、已首发与已完成集合、跨越到达。日志文件含 events 与 registrations 两份记录。摘要使用 SHA-256。全量集合对文件相对名到字节 SHA 的排序紧凑 JSON 求摘要。

|部分|入口|覆盖|
|---|---|---|
|A|[交点](lines.gz)、[域与交集](domain.gz)、[旧场](A/cases.gz)、[例](A/raw)|主 1152，邻点 92，时限对照 2。原归档重合 96|
|B|[权重计数](weights.gz)、[短表](changes.txt)、[子集计时](noise.gz)、[重置](B/index.gz)、[例](B/raw)|160 次，三个独立域标签，96 行扰动|
|C 预测|[提示核对](prompts.txt)、[轨迹](trace.gz)、[P](prediction.gz)、[输入与顺序](work.gz)、[冻结摘要](frozen.txt)|32 人，384 位置。144 个 P。1089 主键、85 校准、32 副本|
|C 计时|[CPU](cpu.gz)、[价格](C/prices.gz)、[误差](numeric.gz)、[覆盖](widths.gz)|新 3 块，18090 调用，额外两次预热不进定价|
|C 执行|[场景](C/cases.gz)、[工作](C/jobs.gz)、[单费](focus.gz)、[例](C/raw)、[输出](matrix.txt)|576 次真实执行，另 12 次单费归因|

CPU 快照按字典无损压缩，标准库 `experiments.E019.snapshot.expand` 恢复每条 block、rep、name、at、done、ns 和 answer 引用。答案字典保留所有返回行。work.gz 的 keys 以固定模型布局版本、阶段、完整有序输入及有序相对路径标识，jobs 记录源和逻辑前缀长度。D1 原始分见 trace.gz，旧组取 E012。所有单场、整数扫描、B 每个权重的损失与请求统计、C 完整配对表均由 current 恢复。清单内路径为重建目录相对路径，A 的 lines、domain，B 的 noise、weights，C 的 numeric、focus、widths 在 Git 中收在本目录。仅保留 8 个完整单场示例。不要将所有重建日志、权重或环境上传。

例如从实测块 19001 的 N06A 恢复首违约位次。

```python
import gzip, json
with gzip.open("results/E019/C/cases.gz", "rt") as handle:
    cases = dict(map(json.loads, handle))
for arm in ("L", "IT"):
    person = cases[f"N06-{arm}-19001-0-R-base"]["people"]["N06A"]
    print(arm, person["delivery"][:2], person["tiered"]["first_late"])
```
