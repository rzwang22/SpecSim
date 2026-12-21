# E018 精简证据索引

[报告](../../reports/E018.md) · [事前预期](../../docs/design/E018.md) · [实验配置](../../experiments/E018/plan.json) · [运行入口](../../experiments/E018/reproduce.sh) · [机器清单](index.json) · [双环境](dual.txt)

所有 gz 文件是按行压缩的 UTF-8 JSON。case 名依次为到达型、轮换、流、策略、D1 报价、D1 标量实付、切换费、定价模式。模式 P 使用预测费用，块号加 D、V、R 分别替换 D1、V、两项。后者同样只使用原报价选树。单列的采集时间为 ns。业务时间为归一化仿真刻度。

## 原始证据与派生数据

* [manifest.gz](manifest.gz) 每行按运行 ID、类别、条件、事件数、注册数、轨迹文件 SHA-256、注册摘要、统计摘要排列。按生成脚本对所有相对路径和 SHA-256 排序后取集合摘要。[raw](raw) 保留 12 条可解压的完整典型事件与注册。其余 932 条可在 current 显示的临时目录中按种子进入 formal/raw 查看。[hand.gz](hand.gz) 是额外三个同刻手例。完整集合的 958 份为 944 个单场文件和 14 个顶层文件，固定测量输入单独计。
* [cases.gz](cases.gz) 含真实来源、各轮路径、设备忙时、每人逐位交付与两套期限。[pairs.gz](pairs.gz) 每行给出左、右运行 ID，五项差依次为排空、TTFT 和、响应和、同一及分层达标数，逐人向量为等待、入批至首位、TTFT、响应、两种达标差。460 对 IT−L，另 40 对 A/I/T 归因。[paired.md](paired.md) 和 [people.txt](people.txt) 可直接阅读，后者首次违约位 0 表示无违约，斜线两侧为 L、IT。
* [proof.gz](proof.gz) 还原每个 d 的配对和及分段证书。path 依次为物理槽、非空成员及根长、模式、N、V 价、入选来源和 token、时间系数。AR 的 N 是根数×1000。见 [segments.txt](segments.txt)、[投影](projection.txt)、[锚点、留一与扰动](b.txt)。[boxes.gz](boxes.gz) 记录四格真实 ID 与首个路径分歧轮。[effects.gz](effects.gz) 按报价、支付、交互列出每人六项及 IT−L 五项。
* [work.gz](work.gz) 含模型摘要、物理输入、逻辑绑定、每次出现、85 个校准键、16 个独立重复及预注册顺序。版本绑定参见[设计](../../docs/design/E018.md)。[cpu.gz](cpu.gz) 用字典压缩名字与逐次答案，按 [snapshot.expand](../../experiments/E018/snapshot.py) 还原，含相对采样时间、block、rep、name、answer 和 ns 字段。ns.total 包含前向与读出，build 和 select 在总项之外。D1 edges 保存 token 和百万分整数。校准与独立副本不进入实付表。
* [prices.gz](prices.gz) 给出每块中位数、MAD、归一分母、有理数价、整数实付和副本减主样本的 5 个逐次差。noise 的身份由块号、copies 名称和从 0 开始的重复号确定。[scores.gz](scores.gz) 包含所有分数或分子偏差，按块、重复、任务名、成员、字段、实测、冻结记录。 [numeric.txt](numeric.txt) 列出首个偏差。
* [analysis.gz](analysis.gz) 按块给 WAPE 精确值和各流对照。values 四行依次为 P、只换 D1、只换 V、全换。effects 是两项主效应与交互，fixed 包含顺序、物理键、开工释放、入批与交付。residual 按物理键、IT−L 次数、阶段、预测、实付、误差贡献给出。[cost.txt](cost.txt) 分组编号用首条流 S01、S02 代表原训练和原保留，8 条表示全体。所有价格均按对应输入逐次收费。

## 如何审查

[初始反例](old.txt) · [修复后](new.txt) · [E017 语义复核](legacy.txt) · [历史回跑](compat.txt) · [五阶段失败集合](red.txt)。每阶段有同名小写前缀的 -before、-errors、-after 文本，分别为原测试 ID、失败原因和修复后测试 ID。[red.sh](../../experiments/E018/red.sh) 从 Git 对象恢复失败，无需任何私人资料。prepare 后在已激活的锁定环境内可另跑 `bash experiments/E018/compat.sh` 重建两代历史。

以下命令在固定检出根目录即可运行，不读权重。第一条给出 S02 在报价 719、实付 718 时第 9 轮的选择；第二条核对 85 个校准输入的 2550 个根预测并打印每块 D1 工作中位单价。未访问的主验证行不能用提交结果推断。

```bash
python3 -S - <<'PY'
from pathlib import Path
from experiments.E018.audit import rows, DATA
raw, = rows(DATA/"raw/orig-0-S02-L-719-718-0-P.gz")
print(next(e for e in raw["events"] if e["step"] == 9 and e["event"] == "select"))
PY
python3 -S - <<'PY'
from statistics import median
from fractions import Fraction
from experiments.E016.reference import Y
from experiments.E018.audit import rows, DATA, rebuild, expand, CODES, ids
w = rebuild()
d = expand(DATA/"cpu.gz")
gold = {tuple(v["ids"] + ids(Y[i][:n])): ids(Y[i])[n]
        for i, v in CODES.items() for n in range(len(Y[i]))}
count = 0
for rec in d["records"]:
    if rec["name"] not in w["cal"]:
        continue
    for (x, p), a in zip(w["cal"][rec["name"]], d["answers"][rec["answer"]], strict=True):
        assert not p and a == [gold[tuple(x)]]
        count += 1
print("matched calibration", count)
for block, p in rows(DATA/"prices.gz"):
    v = [Fraction(p["exact"][j["key"]]) for j in w["jobs"] if j["stage"] == "D1"]
    print(block, round(float(median(v)), 2))
PY
```

标准库输入端与纯事件端可对 current 的完整生成目录分开运行。将下方 OUT 设为实际目录。

```bash
python3 -S -m experiments.E018.audit "$OUT"
python3 -S -m experiments.E018.event_check "$OUT"
```

对报告手算列、控制组、实付四格、WAPE 和三项平均数的附加复算如下。case 已逐字核对逐人和分组表，current 独立核查生成这些表的原始记录。

```bash
python3 -S - <<'PY'
import re
from fractions import Fraction
from experiments.E018.audit import DATA, BASE, FLOWS, rows, unique, name, case, vector, effects
text = (BASE/"reports/E018.md").read_text().replace("−", "-")
anchors = re.findall(r'^[|](\d+)[|](\d+)[|]([-\d, ]+)[|]([-\d, ]+)[|]$', text, re.M)
assert len(anchors) == 10
for d, t, predicted, actual in anchors:
    assert predicted == actual
    assert f"anchor {d} {t} {actual.replace(',', '')} " in (DATA/"b.txt").read_text()
cases = unique(rows(DATA/"cases.gz"))
for r in ("A", "L", "I", "T", "IT"):
    vs = [vector(cases[name(case(f,r))]) for f in FLOWS]
    assert "|" + "|".join(map(str,map(sum,zip(*vs)))) + "|" in text
for b, wape, z in rows(DATA/"analysis.gz"):
    for stage in ("D1","V"):
        assert " / ".join(f"{100*float(Fraction(x)):.2f}" for x in wape[stage]) in text
    v = [list(map(sum,zip(*(a["values"][i] for a in z.values())))) for i in range(4)]
    assert "|" + str(b) + "|" + "|".join(str(x[0]) for x in v + effects(v)) + "|" in text
    for j,x in enumerate(v[-1][:3]):
        assert str(x/(8 if j==0 else 32)) in text
print("checked")
PY
```
