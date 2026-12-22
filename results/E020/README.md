# E020 证据入口

[报告](../../reports/E020.md) · [核验数字](verified.md) · [设计](../../docs/design/E020.md) · [任务书](../../docs/tasks/SpecSim-E020.md) · [预注册](../../experiments/E020/plan.json) · [发布清单](delivery.json)

## 复跑

检出完整 Git 历史后在仓库根目录运行。使用 uv、CPython 3.12.13 和 [普通锁](../../requirements.lock)。prepare 只需预备一次缓存。case 和 current 在无网络、无模型环境运行。current 创建两个干净检出，在打印的临时目录分别保留测试、重建日志、formal 和 old。原始事件、核验报告及登记全部重生。普通测试不依赖新 CPU 测量。完整复跑需留出历史归档展开空间。

```bash
bash experiments/E020/reproduce.sh prepare
bash experiments/E020/reproduce.sh case
bash experiments/E020/reproduce.sh current
bash experiments/E020/reproduce.sh red
```

新硬件采集另用 `bash experiments/E020/reproduce.sh bench`，首次缺原公开权重时可加 `SPECSIM_FETCH=1`。默认缓存为 `~/.cache/specsim-e012`，或令 SPECSIM_MODEL_CACHE 指向按 revision 分目录的缓存。采集使用 [锁](../../experiments/E012/collect.lock)，空闲单机串行运行，另建目录，结果不能替代本轮快照。运行后核验所有块、校准、实际选择和交付。若仅检查已发布文件摘要，可在根目录运行以下命令。

```bash
python3 - <<'PY'
from pathlib import Path
import json,hashlib
h=json.loads(Path("results/E020/delivery.json").read_bytes())["sha256"]
for name,expected in h.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=expected:
        raise SystemExit(name)
print("checked",len(h))
PY
```

## 数据字典

所有 gz 为 gzip 压缩 UTF-8 JSON Lines，显式分数以十进制整数或 p/q 字符串保存。磁盘 JSON 每行一项，单对象文件读第一行。模拟时钟字段沿用历史后缀 us，数值单位为归一化刻度。CPU 时钟为单调纳秒，每块 den 纳秒对应 5000 刻度，不能把两者直接相加。

- [原版反例](old.txt)、[原档复核](compat.txt)、[失败提交](red-commits.txt)、[红测重现](red.txt)、[双环境](dual.txt)。每阶段的 before、errors、after 文件分别是节点结果、去重错误和通过节点。D 另留 [依赖变体修正](d-probe.txt) 和 [临时盘故障](d-storage.txt)。历史调用与输入在 [E019](../E019/README.md)。
- [旧计时重算](bounds.gz) 包含五种费率、独立旧组与 N 组的全部交付截距和斜率、区间及全部五选三口径。[文本锚点](anchors.txt) 中数组次序为 τ=0、750、800，块按 19001 至 19003。lines 每行按排空、切换、TTFT 和、首位前切换和、响应和、末位前切换和、最早腾槽、逐人交付系数、D1 数、V 数存放。
- [全域映射](index.gz) 按 流-臂-价格-块-τ 命名，标签一对一对应 `formal/raw/<标签>.gz`，含文件 SHA-256、事件数、登记数、登记摘要。S 表示 R0 加显式决策差价，P 的块号为 0。边界 750 与基本矩阵同标签只执行一次。[代表性完整事件和登记](examples/) 覆盖 N04 的 A 及 N06 的 L、IT 在 19003/750 下的 R0、R+、显式 S。[业务清单](business.json) 在完整输出集上对相对路径及 SHA-256 映射取规范 JSON 的 SHA-256，不包括自身。
- [场景统计](cases.gz) 包含动作、路径、占用、到达、接纳、逐位交付和两套时限。[工作](jobs.gz) 为轮、阶段、物理键、开工、时长。[抵消明细](pairs.gz) 为 IT 标签、W/S/空闲差和逐键行，行内为键、阶段、单价、IT 与 L 次数、抵消次数、净价。另有 [未抵消总表](net.tsv) 与 [显式 S](split.tsv)。[事前预测](forecast.tsv) 只来自历史费率。
- [实测环境](cpu/environment.gz) 含采集时 Git 版本、预注册摘要、后端和库，另含 [预热](cpu/warm.gz)。[20001](cpu/20001.gz)、[20002](cpu/20002.gz)、[20003](cpu/20003.gz) 各含 425 条校准原记录、冻结分母及时刻与 48 次整流。rep=0/1 分别是前后三元组，组内按实际顺序保留。身份由块、流、臂、半段、请求角色及 [E019 固定提示和 ID](../E019/trace.gz) 绑定。计划到达为 0/0/6000/11000，seen 为首次观察。每轮保留成员、动作、边界、外层起止、内部时长、真实输出和提交。
- [逐工作对齐](alignment.gz) 保存每场轮次、阶段、键、total/build/select、逐项变化、首个动作分歧及误差分项。first 为 null 表示该场工作序列相同，changes 另列分数变化。drift 按实测减预测，shared 与 unique 分别表同流抵消和未抵消项。[部署表](deployment.tsv) 的 error 取预测减实测，kept_except 为 all 表示全域，否则为排除的单流。hits 始终核 IT 对 L 的方向。三臂行的损失和最优集合计入 A。
- [完整分析](analysis.gz) 含七个旧预测与三个新块的交叉、精确均值、逐流和统一部署、先知空间、去一、分项、逐人每位期限和配对受益受损列表。contrast.L 是 IT 相对 L，contrast.A 是 IT 相对 A。people 的 relative 为距计划到达的逐位刻度，late 是违约位次。latency 依次存均值、最近秩 P95。[跨块](overall.gz) 每臂 32 个唯一请求、192 人次。
