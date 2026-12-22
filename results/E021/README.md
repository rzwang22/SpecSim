# E021　证据与复现索引

[中文报告](../../reports/E021.md) · [任务原文](../../docs/tasks/SpecSim-E021.md) · [事前设计](../../docs/design/E021.md) · [顺序、费率输入与模型摘要](../../experiments/E021/plan.json) · [代码](../../experiments/E021) · [交付摘要](delivery.json)

## 入口

在完整 Git 检出根目录运行，需要 Bash 和 uv。只运行一次 prepare 缓存 CPython 3.12.13 与 requirements.lock。case、red 和 current 离线使用缓存。不依赖模型环境，不从文档读取实验答案。由于会重建临时场景，建议留出 1 GiB 以上可用空间，两个环境依次运行。

```bash
bash experiments/E021/reproduce.sh prepare
bash experiments/E021/reproduce.sh case
bash experiments/E021/reproduce.sh red
bash experiments/E021/reproduce.sh current
```

- case 跑 E021 全部回归、私有输入干预、实测调用重放、原事件与独立参考以及可复算表。red 按原提交临时展开，逐个比对预期失败 ID。current 在两个干净的固定检出按 51503 和 92761 运行全量测试、旧档核对、离线重建、字节比较，首行给出临时输出目录。
- `bash experiments/E021/reproduce.sh post results/E021/cpu` 在新目录执行无模型的复测后处理。也可在已安装环境执行 `python -m experiments.E021.post E021 <CPU目录> <不存在的输出目录>`，E020 复测把第一个参数换为 E020。状态文件 status.json 给出可比性、分类总数、第一处和各流第一处。invalid 和 incomparable 均非零退出。失配时不能发布等价收益。复测允许新时间，原件摘要另由 case/current 强制检查。
- **仅新采集**用 `bash experiments/E021/reproduce.sh bench`。需干净检出、原平台可安装的 [模型锁](../../experiments/E012/collect.lock) 和原固定权重，默认读取 `~/.cache/specsim-e012`，可指定 SPECSIM_MODEL_CACHE，需下载时显式设置 SPECSIM_FETCH=1。每次创建独立目录，顺序启动两个进程，再走同一 post。不要并行跑测试或下载。原测量的墙钟不作新采集的合格阈值。

## 文件和单位

.gz 为 gzip 包装的 UTF-8 JSONL，无二进制对象反序列化。整数保持原值，有理数保存为十进制整数字符串或分数字符串，Python 可用 Fraction 读取。时延主表和计时记录用 ns，仿真用合成刻度。个人延迟和期限按本块 5000/den 转为刻度后减计划到达。块与轮从 1 起，半段、位置下标从 0 起。

|对象|用途|
|---|---|
|[mapping.json](mapping.json) / [forecast.tsv](../E020/forecast.tsv)|从 P/0 八行生成二臂及三臂最优集合和稳定选择，实跑仅用 two|
|[history.gz](history.gz) / [past.txt](past.txt)|E020 历史复算，含逐流、逐人、256 组合和 3150 次替换，均非新实测|
|[simulation.gz](simulation.gz) / [events](events)|32 场决策、事件投影、工作键和注册摘要。三份 H 原件，全部事件由 case 重建|
|[frozen.txt](frozen.txt) / [acquisition.json](acquisition.json)|首个新前向前的 GitHub SHA、树、采集提交与 20 个原始文件校验值|
|[会话一](cpu/s1) / [会话二](cpu/s2)|各有 launch、env、warm、六块和 end。进程内的相对时间用原始读数减 launch.start，禁止跨进程相减|
|[blocks.tsv](blocks.tsv) / [summary.json](summary.json)|每块主表、总体、会话、去一块/流、位置分组、时钟异常、目标键的所有窗口、判定及负结果|
|[status.gz](status.gz)|输出可比性、数值差异计数和首例，未访问预测独列|
|[detail.gz](detail.gz)|每块一行。per 为逐流配对，components 为互斥及内含时间，people 为逐位期限，exchange 为相对 A/L/IT 的新增、救回、损益 ID，predictions 含 P、R0、R+ 的 2/3 臂命中明细|
|[impact.gz](impact.gz)|每块一行，changes 为有向同键替换，missing 单列未对齐位置。只做加法诊断|
|[business.json](business.json) / [双环境核对](verified.txt)|确定性输出清单、两环境结果、历史测试 ID 与集合摘要|

兼容说明。E020 的历史 `hits` 只表示 IT−L 符号相同，平对平算命中。E021 的 `it_l_sign_hits/sign_n` 延续这一方向定义，`arm_hits/arm_n` 检查按同分顺序选定的固定臂是否属于实测最优集合。若最低时间为零，相对损失留空。H 不进入这两个预测候选集合。

每个正式块有 seed、attempt、cal、den、freeze、runs。每条校准记录依次是键、轮序、开始、结束、逐行预测、ns、三钟窗口。runs 的 arm 是实验臂，category 是公开标签，chosen 为全流策略，lookups 为查表次数，entry 为入口起止，window 为整场，elapsed 为外层总长。body 中的 flow 是内容，arm 是锁定规则，rounds 内 mode 是轮动作。每轮 slots 在执行期间冻结。delivery 含所有可见提交。keys 与 forwards 一一对应，前向实际调用均在 D1/V 的 total 内，read 也内含。components 的 D1、V、build、select、entry、residual 相加为 T，控制细分 schedule、settle、wrapper、idle、other 相加为 residual。

原始时钟窗口为 [墙起、线程起、进程起、进程止、线程止、墙止]，诊断窗口为 [墙长、线程长、进程长、墙减线程、进程减线程]。summary.table 的 target 依次为流、臂、半段、轮、工作、total、诊断窗口。历史目标 V 键为 `edd8d1dd1fb18bc3813a13f7472bf647b170d4736475a2323221431d3867baea`。enum 依次保存 IT−L、IT−H、L−H、min(L,IT)−H。ranges 在这四列上各存最小、最大、正平负数量。impact.changes 的列为流、臂、半段、轮、阶段、键、原 total、镜像 total、诊断窗口、单臂块价增量、替后块 G 两种、替后总体 G 两种。两种均先锁住原赢家再重取最优，平价时锁 L。flips 四列顺序相同。

以下查询列出所有 H 总体变快但个体变差的块与配对身份，含首次违约位置。删除成本过滤即可列出完整配对。

```bash
python3 - <<'PY'
from fractions import Fraction as F
import json, gzip
with gzip.open('results/E021/detail.gz', 'rt') as z:
    for block in map(json.loads, z):
        for a, fields in block['exchange'].items():
            if F(block['versus'][a]) <= 0:
                continue
            for field, items in fields.items():
                for key in items['worse' if 'worse' in items else 'harm']:
                    print(a, key, field, *[block['people'][arm][key][field] for arm in (a,'H')])
PY
```

## 失败先行

|阶段|失败提交|实现或采集|证据|
|---|---|---|---|
|A0|[bd5a12e](https://github.com/rzwang22/SpecSim/commit/bd5a12ebc2850679882b2fc06669a89147ae490f)|[275e64a](https://github.com/rzwang22/SpecSim/commit/275e64ac9dd4419c20c9d2fcafbdd51e7e64291d)|[原副本](old.txt) · [诊断](new.txt) · [48 红](a0-before.txt) · [绿](a0-after.txt) · [兼容](compat.txt)|
|A|[74e574f](https://github.com/rzwang22/SpecSim/commit/74e574f8203dd9e7d46dc1e840d813dcfd0ff8f2)|[2290e1a](https://github.com/rzwang22/SpecSim/commit/2290e1a9b719c6605d28cc26e8b8427016270224)|[12 红](a-before.txt) · [绿](a-after.txt)|
|B|[02e6b96](https://github.com/rzwang22/SpecSim/commit/02e6b96660b91de4388f9e4491d422874b0b6cc3)|[ed3b735](https://github.com/rzwang22/SpecSim/commit/ed3b735e4110680da13bc6e55c4737cfd78ea590)|[26 红](b-before.txt) · [绿](b-after.txt)|
|C|[b8fb0a3](https://github.com/rzwang22/SpecSim/commit/b8fb0a347c5fbdc9be5f45f26a101f776cf8df4f)|[前向前封存](https://github.com/rzwang22/SpecSim/commit/b60a3e736226912a69e281081c9e9aa47ebd4c51) · [实测](https://github.com/rzwang22/SpecSim/commit/65d7e847d059ab3228121ec1ba3dfa95b3f84fa6)|[18 红](c-before.txt) · [绿](c-after.txt)|
|D|[b528746](https://github.com/rzwang22/SpecSim/commit/b528746bc69f9c5f16da0913e9da9cb79465c084)|[0e6410f](https://github.com/rzwang22/SpecSim/commit/0e6410f9436c48084680a7e768e63293edb83c35) · [9668f3b](https://github.com/rzwang22/SpecSim/commit/9668f3bebdf9894811b500425c3feb6a1b641286)|[50 红](d-before.txt) · [绿](d-after.txt) · [干预](intervention.txt)|

[红测重放](red-replay.txt) 按 [提交表](red-commits.txt) 对照测试 ID。每阶段另存同名前缀的 `-errors.txt`。新接口尚未定义时，失败多为缺失模块，A0 旧入口的实际错误另在原副本输出中复现。没有根据新时间指定有利方向。
