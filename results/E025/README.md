# E025 证据索引

[中文报告](../../reports/E025.md) · [任务书](../../docs/tasks/SpecSim-E025.md) · [实现目录](../../experiments/E025/) · [机读索引与逐流损益](index.json) · [协议预期](../../docs/design/E025.md) · [V 费用与事件字典](../../docs/design/E025-engine.md) · [真实张量](../../docs/design/E025-model.md) · [主量](../../docs/design/E025-C.md) · [故障与复现](../../docs/design/E025-D.md)

## 从固定提交开始

使用完整 Git 历史和 uv，在检出根目录执行。脚本创建独立环境并打印临时目录。默认不调用模型。GitHub 仅下载源码 ZIP 会缺少 Git 对象，不能用来完成版本核验。

```bash
bash experiments/E025/reproduce.sh case
bash experiments/E025/reproduce.sh current
bash experiments/E025/reproduce.sh history
bash experiments/E025/reproduce.sh red
```

- `case` 快速回放符号例、1111/L、λ=15、晚到和单刻度例，同时检查分组结果。
- `current` 在洁净检出上安装两份 CPython 3.12.13 锁定环境，跑完回归、重建、版本校验与目录比较。输出位置为脚本所打印目录的 51503/data 与 92761/data。子目录 sim/raw 包含全部事件。测试输出在同级 tests.log。独立核查可直接执行 `python -S -m experiments.E025.reference "$DATA/sim"` 和 `python -S -m experiments.E025.audit results/E025/cpu "$DATA/measured" --formal`，其中 DATA 指任一 data 目录。
- `history` 用固定 E024 重生，另经本轮严格入口核对原始 CPU 记录及汇总。单独调用可在安装了项目依赖的解释器中使用 `experiments.E025.legacy.post(Path("results/E024/cpu"), Path("runs/fresh-out"), True)`。去掉 True 按 new 核验。输出目标须不存在，核查失败不发布成功目录。修复原因后可用同一路径重试。已有结果一律不覆盖。
- `red` 在隔离副本中逐阶段复演 E025 及 E024 失败节点，只在 ID 和状态与当时一致时成功。详见 [red.txt](red.txt)、[red-replay.txt](red-replay.txt) 及每阶段 before、errors、after 文本。A0 的隔离证据有 [old](old.txt)、[EXDEV](exdev.txt)、[初始路径限制](temp-path.txt)、[严格复核](compat.txt)。[B 最初分歧](b-first.txt)是晚到反例触发的独立参考额度问题。
- `prepare` 单独创建锁定的无模型环境。`post DIR` 对完整新测量目录执行普通核验，标记 new，即使恰与原件相同也不授权 sealed。使用不含符号链接和上级跳转的规范绝对路径。`bench NEW_DIR` 才会采集，需要同款 Apple M4、匹配系统和锁定依赖，固定检查点及 tokenizer 须已由 E012 工具放在本地模型缓存，可设 SPECSIM_MODEL_CACHE。使用全新仓库外目录。该命令不纳入确定性验证，重新计时的纳秒不要求一致。原档保持封存。人工张量测试可在同一模型依赖环境单独运行 `python -m experiments.E025.toy`，无需下载检查点。

## 数据边界

|文件|身份与字段|
|---|---|
|[E019 原始轨迹](../E019/trace.gz)、[基准](paths.gz)、[预注册](plan.json)、[执行队列](schedule.gz)|原 32 条提示与整数树。基准含 rule、flow 和逐步 members、paths、out。实际前向后才核对 out。计划中的 freeze 固定 459 个文件。目录 s0 是诊断，s1 至 s6 对应洗牌种子 25001 至 25006。|
|[代表事件](events/)、[登记摘要](bills.gz)、[轮账本](rounds.gz)、[合成结果](totals.json)|gzip JSONL。事件包各一行，含 events、registrations 和 plan。按 case 标定，时钟单位为合成刻度。对照规则见事件字典。|
|[采集摘要](acquisition.json)、[原始目录](cpu/)、[运行回执](bench.txt)|37 份文件。batch.gz 标定主机、时钟、进程顺序、版本和计划。各会话 launch、env、end 记录启动、128 次空读、环境及终止状态。warm、runs 每行一窗。uid 为会话、类型和本文件从零起计的行号。mirror=0/1，诊断和预热为 −1。|
|[层级诊断](cpu/s0/runs.gz)、[逐行对照](cpu/s0/details.gz)、[FP64](cpu/s0/precision.gz)|proof 给出 ids、pos、see、layers、projection，kv.rows 为各有效行每层 K 后 V 的 SHA-256，keep 为实际物理列，written 为紧凑写回。Top-2 按 U、K、单路径，delta 按 U/K、U/单、K/单存词位和两侧原分数。high 只在触发时存在有效值。|
|[主量回执](summary.json)、[分解](metrics.json)、[配对](pairs.gz)|ns，Fraction 以字符串保存。窗口六时钟为墙、线程、进程、进程、线程、墙。每轮带逻辑 h、c、批形状 p、q、版本、输入签名、实际 pred、visit、out、fwd 区间、read 和 decision。parts 按准备、网络、读取、判决、维护、余项排列，值为全体观测总和，转八流平均每项除 12。pairs 的列为策略、流、会话、镜像、从 1 起的轮号、U/K 轮墙钟、U/K 网络时间。|
|[分组](groups.json)、[逐轮损益](steps.tsv)|所有差为 U−K。TSV 每行覆盖 12 对，sum 列为总 ns，worst_pair_ns 为最小差。groups 的 n、steps 分列实测对和物理轮，retire 与其他分组重叠。|
|[稳定清单](business.json)、[交付清单](delivery.json)、[双环境](repeat.txt)、[历史核查](history.txt)、[重建](rebuild.txt)|业务清单按生成路径覆盖 159 个文件，含所有 147 场事件及两份核验用路径和账本。交付清单覆盖相对 E024 的全部变更，排除清单自身。|

## 提交链

|阶段|失败提交|实现或冻结|
|---|---|---|
|A0|e4ffdcebf965f5b03b86c51651d6161aec6444ff|95e18d8c9223a1a8b326e4c5e5ec55839991f52a|
|A|df67afbfbd56a293465b3fc0767d65b9a2187793|2b0172665d8ce82e5e07cffe511b7d44322bad7f|
|B|567587e6729e2c75342802f3066a0ecad23c52b5|075d6f0cf32887ab97608ef01dba6dc7164eb76d|
|C|2ce367ef999f4aa35219494c3759d5bf14b67d0d|47121978a79b8e9bce74568561384043c15872b0|
|D|26908d17202957dd696d9d3e902873cfd2e01ee7|80e93159bd0fae675c8eb552c6a62f47c6356bdc|

C 预注册树 551972950603da9941ca05a1cd281a6d21e5a3ba。首次采集后的提交 8b20c1f82c7caf81bfbcd638c11fa9cf13821ccf 只含原始文件和清单。统计提交 fe22a26239bf6e3c27f52d5e6b189fe543c5eb7e。最终交付提交在回复中标明。
