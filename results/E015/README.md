# E015 证据目录

[固定源与文件 SHA-256](index.json) · [中文报告](../../reports/E015.md) · [自动表](../../reports/E015-tables.md) · [训练拟合与部署配置](../../experiments/E015/plan.json) · [逐阶段红灯提交](../../experiments/E015/stages.txt)

除授权表为单个 JSON 对象，发布的 gzip 文件均为 UTF-8 JSON Lines。时间为整数归一化刻度，旧字段仍以 `_us` 结尾。候选路径采用 E012 可逆编码，`experiments.E012.codec.unpack` 可还原整数 ID。

| 证据 | 内容与定位 |
| --- | --- |
| [训练成绩](training.gz) · [掩码](masks.json) · [隔离复扫](isolation.json) | 4096 行按 D、掩码、训练流排列，保留每带访问、模式、进程、忙时、排空与完整原日志摘要 |
| [离线证书](bounds.gz) · [包络](frontier.gz) | 64 行。B 和 paths 对应 0 至 47 次切换，null 为不可达。每步含模式和所选非根身份。static 分 A、S。first 给两首动作前沿。proofs 依次为 0、125、500、1250、A、S，另有 S08 的 37、38。包络 path_index 为证书 paths 下标，at_threshold 区分额外交点和四档正式费率 |
| [在线](online.gz) · [比较](groups.gz) | key 依次为区块、D、时限、流、τ、规则。区块 0 对应 1024 主场，另 72 场单块。people 为逐人结果，response 与 ttft 数组为均值、最近秩 P95。vs 列出相对 A、S、掩码的排空差、响应改善和受损、救回和新增超时。分组表中 A、S、B0、static 均按胜、平、负输出流名。负节省保留，ratio 为有理数字符串或 null |
| [逐人差值](people.gz) | 主矩阵掩码相对全 A 的 1024 行，delay 为首次变慢位置的交付差，另列该轮模式、D/V、至当轮的切换数。差值为掩码减 A。延误可由更早的进度或排队变化累积，不能只归因于当轮 |
| [阈值与翻转](extra.gz) · [冲突](conflicts.json) · [历史投影](projection.json) | 8 个训练阈值点和两个强制反转。冲突记录为 D、τ、带号、流一、首动作集合一、流二、首动作集合二。投影记录键、比较事件数、接纳决策数 |
| [独立授权](authorities.gz) · [旧协议补证](legacy.json) | 由独立输入构造的 386+2 份正式与补充计划，旧例另列四份。授权不可从受审事件生成 |
| [九条完整原始轨迹](examples.gz) | S08 两个整数边界，S05 和 S02 的 A、掩码、单次反转及 J/S02 主 D 正切换费例，均含物理登记。全量由 current 重建 |
| [诊断](diagnostic.json) · [旧版反例](a0-old.txt) · [修复结果](a0-new.txt) · [核查](d-run.txt) · [首差](d-notes.txt) | 各阶段 before、after 对应修复前后真实测试 ID。A0 追加授权单测另见 permit-before。D 核查中的 online 含 8 场额外阈值，flip 单列 |

在完整检出执行 `bash experiments/E015/reproduce.sh prepare` 再执行 `bash experiments/E015/reproduce.sh current`。首行输出临时目录，两个种子的 `formal/raw/<case>.gz` 各为压缩的单个 JSON，索引中逐场 sha 对应该 JSON 解压后的原字节。总摘要按相对路径排序，对路径和压缩字节的长度与摘要再次做 SHA-256。仅成功通过两套核查和全目录 diff 后输出 Verified。保留失败现场，不把临时文件当作发布证据。

```bash
python3 - <<'PY'
import gzip, json
with gzip.open("results/E015/online.gz") as f:
    for line in f:
        r=json.loads(line)
        if r["key"]==[0,3000,"equal","S02",0,"mask"]:
            print(r["modes"],r["people"]["S02B"],r["vs"]["A"])
PY
```
