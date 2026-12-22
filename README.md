# SpecSim

SpecSim 是一个小型投机解码离散事件仿真器。静态工作图、串行 AR、标准链式 SD 与并行贪心窗口共用一个 SimPy 执行核心。每个场景独立，场景内只有一个虚拟时钟，原始合成场景用整数微秒。E012 引入模型候选与目标，E013 另用归一化刻度重跑，并单列 CPU 实测纳秒。

## E022　固定三比五配额的整流分流

[中文报告](reports/E022.md) · [数据与证据索引](results/E022/README.md) · [原始 CPU 记录](results/E022/cpu) · [逐流配对](results/E022/paired.tsv) · [预注册](docs/design/E022.md)

八条已知流中，冻结预测给 N03、N06、N08 选 L，其他用 IT。与 56 套等配额轮换独立实跑相比，H 平均每组八流节省 34.611 ms（1.897%），七个会话均正向。12 个块更慢，分层时限新增 46 人次违约。结论限于本机 CPU 与这批流。常规复验只用冻结记录和完整 Git 历史。

```bash
bash experiments/E022/reproduce.sh prepare
bash experiments/E022/reproduce.sh case
bash experiments/E022/reproduce.sh current
```

## E021　已知流类别下的整流分流

[中文报告](reports/E021.md) · [证据索引](results/E021/README.md) · [12 块主表](results/E021/blocks.tsv) · [预注册](docs/design/E021.md) · [固定顺序](experiments/E021/plan.json)

先按 E020 的 P 预测固定 N03、N06、N08 用 L，其余用 IT。计时内查表并独立执行 H，在本机两会话的八流等权样本中，较跨块最佳固定 IT 平均节省 49.110 ms（3.379%）。有一个块更慢，分层时限新增两次违约。仅适用于已知类别，离线核查无需模型权重。

```bash
bash experiments/E021/reproduce.sh prepare
bash experiments/E021/reproduce.sh case
bash experiments/E021/reproduce.sh current
```

## E020　整条请求流的 CPU 配对验证

[中文报告](reports/E020.md) · [独立核验数字](results/E020/verified.md) · [结果与复现入口](results/E020/README.md) · [事前设计](docs/design/E020.md) · [冻结顺序](experiments/E020/plan.json)

在 N01 至 N08、自然切换的三块单线程 CPU 连续执行中，第一块 P 逐流方向全对，统一选 IT 却多付 2.884 ms，后两块 IT 最快。跨块方向不确定。普通复验使用已冻结实测记录，无需模型权重。

## E019　逐流与统一部署

[中文报告](reports/E019.md) · [证据索引](results/E019/README.md) · [事前设计](docs/design/E019.md) · [配置](experiments/E019/plan.json) · [逐流结果](results/E019/streams.tsv) · [损失](results/E019/deployment.tsv)

新八流零费预选 IT，三个同批 CPU 价格块均无统一部署损失。切换费 750 时，每流的 IT 与 L 排空方向全对，总排空却三块都选错。普通复现使用已冻结整数轨迹与计时，无需加载模型。

```bash
bash experiments/E019/reproduce.sh prepare
bash experiments/E019/reproduce.sh case
bash experiments/E019/reproduce.sh current
```

## E018　起草价格和策略排名

[任务书](docs/tasks/SpecSim-E018.md) · [事前设计](docs/design/E018.md) · [中文报告](reports/E018.md) · [逐流与逐人对照](results/E018/paired.md) · [配置](experiments/E018/plan.json) · [证据索引](results/E018/README.md)

按八条原流各自的排空时间选 IT 或 L，预测与三块 CPU 费用仿真均同向。响应总差有两块反号。首位更快的 S05A 仍新增分层违约。保留了报价断点、内容重组反例和实测分数偏差。

先运行 `bash experiments/E018/reproduce.sh prepare`，再以 `case` 快验或 `current` 离线双环境复现。独立恢复失败集合用 `bash experiments/E018/red.sh`。只有新测量 `bench` 需要本地模型缓存。

## E017　首轮、全员末位和补位时切换 AR

[任务书](docs/tasks/SpecSim-E017.md) · [事前设计](docs/design/E017.md) · [中文报告](reports/E017.md) · [逐人结果](results/E017/people.md) · [配置](experiments/E017/plan.json) · [精简数据索引](results/E017/index.json)

原到达、主价、零切换费下 IT 对 L 平均排空与 TTFT 均降低，但 6 人 TTFT 变慢，分层时限新增 S05A 违约。低价与分散到达的反例、CPU 计时和切换交点见报告。

完整检出后运行 `bash experiments/E017/reproduce.sh prepare`，再以 `case` 快验或 `current` 双环境重建。红测恢复用 `bash experiments/E017/red.sh`。仅可选的 `bench` 需要本地模型。默认零附件。

## E016　分阶段起草与提前结束

[任务书](docs/tasks/SpecSim-E016.md) · [事前设计](docs/design/E016.md) · [中文报告](reports/E016.md) · [自动统计](results/E016/tables/tables.md) · [冻结配置](experiments/E016/plan.json) · [数据索引](results/E016/index.json)

主价下固定首层比 AR 平均少 9054.75 刻度。动态扩展再省 987.5，全部来自训练流 S05D。保留流增量为零，低价下动态策略反而更慢。CPU 配对计时独立于冻结轨迹。

完整检出执行 `bash experiments/E016/reproduce.sh prepare`，随后 `bash experiments/E016/reproduce.sh current`。快速复核用 `case`，可选本机计时用 `bench`。常规复跑离线且不读取权重。

## E015　起草前整批选择 AR 或 SD

[任务书](docs/tasks/SpecSim-E015.md) · [手算与设计](docs/design/E015.md) · [研究报告](reports/E015.md) · [自动表](reports/E015-tables.md) · [冻结配置](experiments/E015/plan.json) · [复现索引](results/E015/index.json)

主 D=4902 下，知道未来时切换有收益。只读当前根形状的训练掩码选择了全 AR。D=3000 时，零切换费下训练四流合计省 1017 刻度，保留四流多用 34894。所有费用均为归一化仿真刻度。

完整检出后运行 `bash experiments/E015/reproduce.sh prepare` 和 `bash experiments/E015/reproduce.sh current`。快速复核用 `case`，重现各阶段失败用 `bash experiments/E015/red.sh`。常规复跑只读冻结输入，无需模型。

## E014　形状报价、实际扣费与选树

[任务书](docs/tasks/SpecSim-E014.md) · [预期和设计](docs/design/E014.md) · [中文报告](reports/E014.md) · [逐流及个体对照](reports/E014-tables.md) · [配置](experiments/E014/plan.json) · [证据索引](results/E014/index.json)

主 D 下，对相同形状收费的两臂开放形状报价后，deadline_tree 在两类时限各多达标 1 人，平均排空均变慢。低 D 分层反而新增 S03A 违约。时间为 CPU 训练计时归一化的仿真刻度。

完整检出后运行 `bash experiments/E014/reproduce.sh prepare` 和 `bash experiments/E014/reproduce.sh current`。快速样例用 `case`。常规复现无模型下载，仅 `model-check` 单独核验真实模型。默认零附件。

## E013　真实树验证、CPU 费用与在线收益边界

[任务书](docs/tasks/SpecSim-E013.md) · [事前预期](docs/design/E013.md) · [实验报告](reports/E013.md) · [完整表与个体差集](reports/E013-tables.md) · [计时与分流配置](experiments/E013/plan.json) · [数据索引](results/E013/index.json)

真实模型全树 1,855 行有 1 处 FP32 Top-1 翻转，不能断言全行等价。实际选树 2,232 行无翻转，两条真实闭环流的 96 位输出与同机 AR 相同。用单线程无缓存 CPU 的训练计时比重跑，原 S02、S03 严格全胜消失。

完整 Git 检出后，依次用 `bash experiments/E013/reproduce.sh prepare` 和 `bash experiments/E013/reproduce.sh current`。常规复现不需要权重。另有 `case S02 S03`、`model-check` 和 `bench`，后两项才运行模型。默认零附件。

## E012　真实模型候选与请求级选树

[任务书](docs/tasks/SpecSim-E012.md) · [事前预期与实现](docs/design/E012.md) · [实验报告](reports/E012.md) · [逐条件与逐人证据](reports/E012-tables.md) · [冻结配置](experiments/E012/plan.json) · [数据索引](results/E012/index.json)

32 条固定提示、8 条流。CPU 上的 Pythia-14M 生成两层候选，Pythia-70M 提供有效词表约束下的 greedy 目标。主口径下，deadline_tree 比 Efficiency 多救回 3 人次，较同规则 AR 少达标 11 人次。时延均为合成虚拟时间。

完整 Git 检出后，首次用 `bash experiments/E012/reproduce.sh prepare` 缓存轻量依赖。用 `bash experiments/E012/reproduce.sh current` 离线复跑双环境，或用 `bash experiments/E012/reproduce.sh case` 检查 S03 的行转移。仅在需要从固定权重重新采集时单独运行 `bash experiments/E012/reproduce.sh collect`。默认零附件。

## E011　接纳与起草后选树

[任务书](docs/tasks/SpecSim-E011.md) · [事前手算和设计](docs/design/E011.md) · [报告](reports/E011.md) · [对照与逐人证据](reports/E011-tables.md) · [数据索引](results/E011/index.json)

从 E010 起草前接纳出发，候选真实发布后再决定验证哪棵子树。C2 在相同物理费用下把一行从 A 移给 B，达标由 1/2 变为 2/2。仅改 B 的私有目标后，同一动作降至 0/2。结果限于合成模型。

完整 Git 检出后运行 `bash experiments/E011/reproduce.sh current`。脚本用 uv 新建两套锁定环境，重建并核对各场原始证据。已安装依赖时可用 `python -m experiments.E011.single` 快速检查 C2。历史链按需使用 `full`。默认零附件，只有需要时才调用 `bash experiments/E011/reproduce.sh pack-lite /tmp/specsim-e011.zip`。

## E010　请求级解码时限与在线接纳

[任务书](docs/tasks/SpecSim-E010.md) · [事前手算](docs/design/E010.md) · [报告与复现步骤](reports/E010.md) · [全量配对和受损请求](reports/E010-tables.md) · [实现和独立核查](experiments/E010/) · [合成数据](results/E010/)

协议 `online-3` 在请求到达时公开首位和续发预算。deadline 只决定 FIFO 队首接纳人数。合成四人例中，空树能救回首位超期的请求，非根跨桶则使 Trim 从三人达标降至零人。运行 `bash experiments/E010/reproduce.sh` 复现双环境及历史证据，已复核历史时可加 `current`。

## E009　形状感知的在线接纳

[任务书](docs/tasks/SpecSim-E009.md) · [事前手算](docs/design/E009.md) · [报告](reports/E009.md) · [逐流及受损请求表](reports/E009-tables.md) · [配置和核查器](experiments/E009/) · [数据](results/E009/)

在线协议 `online-2` 在本轮起草前只选择 FIFO 接纳人数。C2 主例的 SD 排空从最佳固定上限的 38 降至 35 µs，同样允许动态接纳的 AR 用 29 µs。C3 和 C4 分别展示漏估非根跨桶、减少等待却推迟首 token 的反例。均为合成仿真。

运行 `bash experiments/E009/reproduce.sh` 复现双环境、历史快照、正式场次和独立核查。单组执行、纯事件重放与归档解压命令见报告。

## E009-A0　同请求兄弟节点的发布与退休

[任务书](docs/tasks/SpecSim-E009-A0.md) · [事前推导](docs/design/E009-A0.md) · [修订报告](reports/E009-A0.md) · [最小配置和变换](experiments/E009-A0/) · [修复前后证据](results/E009-A0/)

在线重放按路径匹配已声明的节点，允许同一请求的独立兄弟交换发布和退休回调。父节点需要先发布，选择、丢弃清单和导出顺序保持稳定。独立输入核查按请求和节点定位实际冲突，缺失时报告下一道业务屏障。未更改生产执行和计费。

在完整 Git 检出或本轮解压包中运行 `bash experiments/E009-A0/reproduce.sh`。仅复查新增测试可在锁定环境执行 `python -m pytest -q -W error tests/test_e009_a0.py`。本阶段只包含 A0 前置回归。

## E008-R1　事后证明与同刻事件核查

[任务书](docs/tasks/SpecSim-E008-R1.md) · [事前预期](docs/design/E008-R1.md) · [修订报告](reports/E008-R1.md) · [最小反例生成器](experiments/E008-R1/) · [逐例证据](results/E008-R1/)

可达根的原始发布列表先通过容量、唯一性、结构与分数检查，再参与离线选树。输入核查和纯事件重放分别判断局部依赖与全批同步。独立成员可在同一时刻交换回调，旧批全部结算后才能补位。生产事件、策略和原 E008 结论保持不变。

从完整检出或本轮审查包运行 `bash experiments/E008-R1/reproduce.sh`。脚本在两个新环境中验证当前代码，另用对应旧提交复现预期失败，并核对历史 88 份、E008 原 112 项及本轮 33 份证据。快速回归用 `python -m pytest -q -W error tests/test_e008_r1_*.py`。

## E008　在线到达、逐轮组批与请求时延

[任务书](docs/tasks/SpecSim-E008.md) · [预期与设计](docs/design/E008.md) · [完整报告](reports/E008.md) · [配置](experiments/E008/) · [主线事件](results/E008/main-events.jsonl) · [45 个条件](results/E008/cases/members.csv) · [全部归档](results/E008/)

同一个仿真时钟驱动外部到达与设备工作。轮中冻结成员，轮末同步后按 FIFO 补位。基础桶下七人在 11 或 12 µs 到达，Efficiency 相对 Trim 的排空差分别为 +8 和 −1 µs。增加 9 行桶后两者的排空差变为 −6 和 −1 µs。同流 AR 在这四个条件均为 32 µs。结果仅适用于本组合成输入。

完整复现从 Git 完整检出或解压的审查包运行 `bash experiments/E008/reproduce.sh`。需要 Bash、Git、python3、uv、shasum、CPython 3.12.13 和锁定依赖缓存或网络。下列命令适用于已安装锁定依赖的环境，输出目录须新建。每个请求显式提供非负整数 `arrival_us`，每个 SD 批预算至少为槽数 m。归档中的压缩事件可用报告末尾的标准库命令解压并核对。

```bash
python -m specsim.e008 --config experiments/E008/cases.json --output-dir runs/e008-trial
python -m specsim.e008 --events runs/e008-trial/events.jsonl --output-dir runs/e008-replay
python -S experiments/E008/check.py runs/e008-trial --config experiments/E008/cases.json
(cd results/E008 && shasum -a 256 -c stable.sha256)
```

## E007-R1 组内排名、配对资格与导出后核查

[任务书](docs/tasks/SpecSim-E007-R1.md) · [手算、口径与注册示例](docs/design/E007-R1.md) · [修订报告](reports/E007-R1.md) · [反例输入](experiments/E007-R1/cases.json) · [成员](results/E007-R1/members.csv) · [配对](results/E007-R1/pairs.csv) · [分母与胜负](results/E007-R1/counts.csv) · [逐字段核对](results/E007-R1/overlap.json)

一个策略因回放缺口中止时，保留它已支付的费用，整组不排名。其余完整且正耗时的配对仍可比较。全部正式结果、策略和参数沿用 E007。完整复跑使用 Bash、python3、uv、Python 3.12.13 和 shasum。首次安装需要网络或相应缓存。在完整 Git 检出或已解压的审查包根目录运行下列命令。也可在空目录中用脚本的绝对路径启动复跑。

```bash
bash experiments/E007-R1/reproduce.sh
python3 -S experiments/E007/check_analysis.py results/E007 --manifest manifest-51503.json \
  --supplement results/E007-R1 --hindsight-plan experiments/E007-R1/hindsight.json
(cd results/E007-R1 && shasum -a 256 -c stable.sha256)
```

仅核对归档可直接执行后两条。正式脚本每个种子都核对原事件、六表、五张分析表和四组事后路径。旧版故意失败的测例与当前全套测试分开计数。新输入使用下节的单次运行命令并为仿真、主核查、导出和最终核查指定相同的 `--config`。导出目标应已有主仿真数据且无同名分析表。没有事后分析需求时省略生成事后文件的命令与 `--hindsight-plan`，核查器会说明跳过原因。

## E007 公开成本与主动少选

[任务书](docs/tasks/SpecSim-E007.md) · [事前手算与设计](docs/design/E007.md) · [实验矩阵](experiments/E007/cases.json) · [报告](reports/E007.md) · [逐组配对](results/E007/contrasts.csv) · [全部证据](results/E007/)

两请求、同一 B=6。按桶时效率策略只选两个非根，18 µs 排空，裁剪控制 19 µs，同批 AR 15 µs。精确行下仅降低末级分数，仍然全中，少选让排空从 15 增至 18 µs。分数、单轮进度及全程时间分开报告。

从完整仓库检出或解压审查包根目录执行 `bash experiments/E007/reproduce.sh`。该入口同时复核所有历史实验、隔离的预期失败和当前版本。需 Bash、python3、uv、Python 3.12.13、shasum，首次安装需网络或相应缓存。有缓存时可设 `UV_OFFLINE=1`。单次验证使用未占用的输出目录。

```bash
uv venv --python 3.12.13 .venv-e007
source .venv-e007/bin/activate
uv pip install --require-hashes -r requirements.lock
uv pip install --no-deps --no-build-isolation -e .
python -m pytest -q -W error
python -m specsim.e007 --config experiments/E007/cases.json --output-dir runs/trial007
python -m specsim.e007 --events runs/trial007/events.jsonl --output-dir runs/replay007
for f in runs/replay007/*.csv; do cmp "$f" "runs/trial007/$(basename "$f")"; done
python -S experiments/E007/check.py runs/trial007
python -S experiments/E007/contrast.py runs/trial007
python -S experiments/E007/hindsight.py > runs/trial007/hindsight.jsonl
python -S experiments/E007/check_analysis.py runs/trial007 --hindsight-plan experiments/E007-R1/hindsight.json
(cd results/E007 && shasum -a 256 -c stable.sha256)
```

`specsim.e007` 接受 E006 形状控制及 trim、efficiency。离线配对工具也支持非空策略子集，报价为空时仍写 18 列表头。仅有形状费率的静态 single 可用 `batch_stats.replay` 四表。专用形状六表要求 ar_single 或带 batch_budget、policy 的动态 single。旧实验的完整复跑脚本按其当时的版本检查历史目录，当前版本复核全部内容使用上方 E007-R1 入口。

## E006 同批 AR、形状相关时延与桶填充

[任务书](docs/tasks/SpecSim-E006.md) · [事前手算与设计](docs/design/E006.md) · [配置](experiments/E006/cases.json) · [报告](reports/E006.md) · [事件与统计](results/E006/)

保持相同的 B1 两请求和轮转规则，预算从 4 增至 6 省下一轮。精确行计费使排空从 25 降至 22 µs，按桶计费使排空从 25 增至 26 µs。同批 AR 均为 20 µs。模型只模拟预设形状和合成费用。

在完整 Git 克隆或独立审查包根目录运行 `bash experiments/E006/reproduce.sh`。脚本使用 uv、Python 3.12.13、Bash 和 shasum，保留两套新环境和复跑输出。缓存已有 Python 与锁定依赖时可设 `UV_OFFLINE=1`。各历史提交的预期失败会与正式测试分开显示。仅运行本轮可用以下命令，输出目录需尚不存在。

```bash
uv venv --python 3.12.13 .venv-e006
source .venv-e006/bin/activate
uv pip install --require-hashes -r requirements.lock
uv pip install --no-deps --no-build-isolation -e .
python -m pytest -q -W error
python -m specsim.e006 --config experiments/E006/cases.json --output-dir runs/e006-trial
python -m specsim.e006 --events runs/e006-trial/events.jsonl --output-dir runs/e006-rebuilt
python -S experiments/E006/check.py runs/e006-trial
(cd results/E006 && shasum -a 256 -c stable.sha256)
```

E005 与 E006 的运行及核查入口现拒绝重复键和未知控制键。E005 仍用整数 `v`。E006 的 `models` 数组显式选择 `fixed`、`exact` 或 `bucket`，`budgets` 数组指定每步 SD 的逻辑行上限。详见[参数定义](docs/design/E006.md)。

## E005 多请求动态选树与批预算

[任务书](docs/tasks/SpecSim-E005.md) · [论文口径及手算](docs/design/E005.md) · [配置](experiments/E005/cases.json) · [报告](reports/E005.md) · [事件与六张表](results/E005/)

在同一逻辑批内先给每请求留一个根行，再用公开路径分数分配剩余行。B1 三种策略同样验证六行、首轮都提交六位，R 和 S 的完成时刻分别为 14/14、7/21、21/7 µs。合成成本固定，仅验证决策与执行。

在有完整历史的检出目录或解压的审查包根目录执行 `bash experiments/E005/reproduce.sh`。需要 uv 和 Python 3.12.13，首次安装依赖需要网络或预置缓存。逐轮的预期失败来自隔离的历史版本。单次运行与纯事件重放可用下列命令，输出目录需尚不存在。

```bash
uv venv --python 3.12.13 .venv-e005
source .venv-e005/bin/activate
uv pip install --require-hashes -r requirements.lock
uv pip install --no-deps --no-build-isolation -e .
python -m pytest -q -W error
python -m specsim.e005 --config experiments/E005/cases.json --output-dir runs/e005-trial
python -m specsim.e005 --events runs/e005-trial/events.jsonl --output-dir runs/e005-rebuilt
python experiments/E005/check.py runs/e005-trial
(cd results/E005 && shasum -a 256 -c stable.sha256)
```

## E004-R1 批请求与事件重放修订

[任务书](docs/tasks/SpecSim-E004-R1.md) · [事前预期](docs/design/E004-R1.md) · [修订报告](reports/E004-R1.md) · [修复前后证据](results/E004-R1/)

用完整克隆或审查包在根目录运行 `bash experiments/E004-R1/reproduce.sh`。脚本在两个新环境分别运行交付版本的全套测试，并用审查基线独立复现 61 项预期失败。随后核对 26 件历史文件和 3 件修订记录。短块缺口的 `offset` 与 `gap_offset` 表示首个不可用位置，`confirmed` 只含已确认输出。

## E004 多请求与双批流水

[任务书](docs/tasks/SpecSim-E004.md) · [论文、假设与手算](docs/design/E004.md) · [配置](experiments/E004/cases.json) · [实验报告](reports/E004.md) · [原始事件与统计](results/E004/)

完整克隆或解压审查包后，在根目录执行 `bash experiments/E004/reproduce.sh`。使用 uv 和两套新环境，复跑全部测试、18 份历史稳定文件、A0 探针和 6 份 E004 稳定文件。只跑本轮可在下方锁定环境内执行以下命令。

```bash
python -m pytest -q -W error
python -m specsim.e004 --config experiments/E004/cases.json --output-dir runs/e004-replay
```

一个 trial 内所有请求共用 Engine.run。输入按 workload 列表顺序入队。修改配置副本中的 m 可改变每批容量，d、v 为每个物理批的正整数 µs，x、y 为非负传输时间，shared 让 D、V 争用同一设备。策略 serial 和 dual 使用同一组输入，ar 每步只验证一位。按 case_id 将 events.jsonl 分组，交给 [replay](specsim/batch_stats.py) 复算工作、调度步、请求和全局汇总。注册顺序单列，判决与可见提交分别看 verdict 和 commit。合成数据不能外推 GPU 速度。

## E003.5 起草方法的可扩展性

[任务书](docs/tasks/SpecSim-E003.5.md) · [接口与事前手算](docs/design/E003.5.md) · [输入](experiments/E003.5/cases.json) · [实验报告](reports/E003.5.md) · [原始事件和四张表](results/E003.5/)

从仓库根执行 `bash experiments/E003.5/reproduce.sh` 可创建两个新环境，复跑全套测试、身份探针和全部历史与本轮稳定数据。需要 uv 与锁定依赖，保留脚本打印的临时输出目录。仅运行新实验时，按下方安装步骤激活环境，再执行以下命令。

```bash
python -m pytest -q -W error
python -m specsim.e035 --config experiments/E003.5/cases.json --output-dir runs/e035-replay
```

新串行协议在一个请求内允许一次 D 产生零至多个节点。可在配置副本中独立修改 `selection`、`budget`、`draft_us`。例如 C3-other 保留候选表，把首轮选择改为 `["a","ab","ax"]` 可复查纠正与叶后补位的区别。根占一行，表中路径相对初始 prompt，输出限额包含 ␃。按 case_id 将 JSONL 分组，调用 [replay](specsim/pool_stats.py) 可仅从事件复算占用、节点分类、轮和请求。新起草器按[注册表](specsim/drafters.py)接入，或向 [run_pool](specsim/proposals.py) 注入。仅支持 CPU 确定性合成时延，新候选池不接异步和窗口协议。

## E003-R1 停止、取消和统计边界

[修订单](docs/tasks/SpecSim-E003-R1.md) · [修订报告与完整复现](reports/E003-R1.md) · [修复前后合成记录](results/E003-R1/)

激活环境后执行 `python -m pytest -q -W error tests/test_e003_r1*.py` 检查新增回归。用 `PYTHONPATH=. python tests/e003_r1_cases.py | cmp - results/E003-R1/after.jsonl` 核对修订记录。异步复用等待从后续验证实际开工绑定确认，跨窗接受仍以判决为准。

## E003 同一请求的并行起草与验证

[任务书](docs/tasks/SpecSim-E003.md) · [论文映射、手算和事件字典](docs/design/E003.md) · [输入](experiments/E003/cases.json) · [报告](reports/E003.md) · [事件和汇总](results/E003/)

先按下方环境步骤安装。A 的旧版反例单独归档。正式命令一次运行 A 的异步协议与 B 的三策略对照。输出目录必须不存在。

```bash
python -m pytest -q -W error
python -m specsim.e003 --config experiments/E003/cases.json --output-dir runs/e003-replay
```

B 的草稿表按**完整父路径**给出下一字符。修改 gamma、limit、duration_us 或 private_target 时，应补齐各策略实际可达的路径。全局 duration_us 可由单例覆盖。核查时用 events.jsonl 按 case_id 分组，交给 [summarize_windows](specsim/windows.py) 重建窗口增量与请求总量。两轮复跑、基线探针和历史比对见[报告](reports/E003.md)。公开上限按已提交字符计，␃ 占一个位置。回放缺口单列，不补造结果。

## E002 动态解码

[任务书](docs/tasks/SpecSim-E002.md) · [配置与设计](docs/design/E002.md) · [输入](experiments/E002/cases.json) · [报告](reports/E002.md) · [事件、按轮与按请求汇总](results/E002/)

安装后，从根目录执行以下两条命令。第一条运行所有历史与本轮测试，第二条对配置中的每组输入分别运行 AR 和 SD。输出目录须为新目录。

```bash
python -m pytest -q
python -m specsim.e002 --config experiments/E002/cases.json --output-dir runs/e002-replay
```

修改配置副本中的 k、limit 或 duration_us 可改变策略与模拟时延。更换 private_target 时要为新近可达的已提交前缀补全草稿表。␃ 表示一个 EOS，计入输出与上限。5 个有意缺少回放信息的运行单列为未覆盖，详见报告。旧版的静态参数修改示例见下文。

## E001 静态实验与 R1

[先验预测和依据](docs/design/E001.md) · [合成输入](experiments/E001/cases.json) · [独立手算测试](tests/) · [实验报告](reports/E001.md) · [原始结果](results/E001/)

[E001-R1 修订报告](reports/E001-R1.md) · [后继依赖回归](tests/test_r1.py) · [修复前后合成记录](results/E001-R1/)

R1 将工作终止和草稿可用性分开检查。单位置验证可用 `"consumes":{"R":"D"}` 绑定同请求的直接起草前驱。旧格式按请求推断唯一的直接起草前驱，显式 `"consumes":{}` 只保留顺序约束。详见[依赖规则](docs/design/E001.md#e001-r1-后继工作的输入有效性)。激活环境后可用 `python -m pytest -q tests/test_r1.py` 单独复查修订。

## 从空环境安装和复现

从仓库根执行。支持 Python 3.11+，本轮实跑版本由 `.python-version` 固定为 CPython 3.12.13。使用 uv，锁文件含运行、构建和测试依赖及哈希，SimPy 4.1.2、pytest 9.2.0。无需 GPU 或外部推理服务。

```bash
uv venv --python 3.12.13 .venv
source .venv/bin/activate
uv pip install --require-hashes -r requirements.lock
uv pip install --no-deps --no-build-isolation -e .
uv pip check
python -m pytest -q
python -m specsim.e002 --config experiments/E002/cases.json --output-dir runs/e002-r1
python -m specsim.e002 --config experiments/E002/cases.json --output-dir runs/e002-r2
for file in events.jsonl requests.csv rounds.csv; do
  cmp "runs/e002-r1/$file" "runs/e002-r2/$file"
  cmp "runs/e002-r1/$file" "results/E002/$file"
done
python -m specsim.e001 --config experiments/E001/cases.json --output-dir runs/e001-r1
python -m specsim.e001 --config experiments/E001/cases.json --output-dir runs/e001-r2
cmp runs/e001-r1/events.jsonl runs/e001-r2/events.jsonl
cmp runs/e001-r1/summary.csv runs/e001-r2/summary.csv
cmp runs/e001-r1/events.jsonl results/E001/events.jsonl
cmp runs/e001-r1/summary.csv results/E001/summary.csv
```

已有相应环境时直接激活。每条实验命令独立运行对应实验的全部配置，输出目录必须未创建。重复复现可将 r1、r2 换成 r3、r4。已装相同 Python 的环境也可用 `python -m venv .venv`，激活后以 `python -m pip` 替代 `uv pip`。只比较事件和汇总，清单另存启动时的 Git 版本、命令与墙钟。解压审查包时无 Git 元数据，重跑清单的版本字段为空，归档版本见包内说明。

### 改一个 E001 输入

下面在忽略目录中产生独立配置，改变验证时延与目标流，不覆盖正式数据。

```bash
mkdir -p runs
python - <<'PY'
import json
from pathlib import Path
cfg = json.loads(Path("experiments/E001/cases.json").read_text())
case = next(c for c in cfg["cases"] if c["case_id"] == "C2")
cfg["cases"] = [case]
case["case_id"] = "custom"
case["duration_us"]["V"] = 3700
case["private_targets"]["R"] = "axy"
Path("runs/custom.json").write_text(json.dumps(cfg))
PY
python -m specsim.e001 --config runs/custom.json --output-dir runs/custom-01
```

## E001 审查入口

- [policy.py](specsim/policy.py) 检查静态工作图、含根预算和选中树。只传公开字段。替换策略时构造新的 Plan，排队规则在 priority。
- [engine.py](specsim/engine.py) 管理单个 SimPy 环境、容量为 1 的资源占用表和同刻结算。每个工作一次 timeout。时延函数接受 Work 并返回正整数。
- [verification.py](specsim/verification.py) 私有目标只在验证完成时与开工快照匹配。验证接口接收请求、已提交前缀和入选路径，返回 Verdict。
- [state.py](specsim/state.py) 更新请求前缀、候选、祖先和失效原因。待定后缀不是输出。失效整项与尾段有包含关系。
- [stats.py](specsim/stats.py) 的 summarize 仅以单场景事件为输入。[契约测试](tests/test_contract.py) 从 JSONL 重放所有案例并逐列核对 CSV。输入及字段详见[设计记录](docs/design/E001.md#输入与事件字典)。

当前不含在线组批、动态预算优化、随机采样、KV 管理、CUDA Graph、算子或真实硬件成本。固定时延不能用于预测真机性能。

## 协作和版本

自 E001-R1 起，唯一授权目标为用户已设为 Public 的 [rzwang22/SpecSim](https://github.com/rzwang22/SpecSim)。历史任务书与报告保留原有记录。按 [AGENTS.md](AGENTS.md) 核实实际推送地址、账号、可见性和起始版本。main 保留初始化基线，E001 修订在 exp/e001 追加。E002 从审核通过的 d6089a67daf8db02c2a34e50d04144a3152bb261 创建 exp/e002。E003 从审核通过的 c449fe85e195f254b39f1da6b8fc3c94dfdcfee4 创建 exp/e003。只暂存本轮可公开的研究代码、文档与脱敏合成结果。排除凭证、私有 trace、未公开数据和独立审查或盲测材料。检查差异与待推送提交，复跑回归并显式推送实验分支。使用 git ls-remote 核对完整 SHA，每轮从提交导出仓库外的审查包。不更改可见性、不强推、不合并，交付后等待研究者审查。
