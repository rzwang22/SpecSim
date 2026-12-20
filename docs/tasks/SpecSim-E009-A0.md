# SpecSim E009-A0　同一请求内的兄弟节点事件顺序

这份说明可单独交给Codex，范围仅限E009的前置回归。E008-R1的研究结论通过独立审查。当前两个遗留问题局限在外部重排日志上，不要求重做E008实验设计。

## 基线和工作范围

从公开仓库[SpecSim的固定提交](https://github.com/rzwang22/SpecSim/commit/c22f2046b8fa4763435da8fc63ea9234723090dc)新建 `exp/e009`。若已有该分支，先核实历史，保留已有工作。阅读AGENTS.md、E008和E008-R1任务书，遵循已有提交约定。将本说明保存为 `docs/tasks/SpecSim-E009-A0.md`。只使用公开任务和仓库材料，不查找私人审查资料。

先手算预期，构建失败回归，记录固定基线行为并提交。再实现最小修复，提交代码、测试及修订证据。保持E008确定性生产顺序、原始事件、资源计费、选择次序及已归档结果不变。不要在全局重排日志，勿将两套核查器合并或相互调用。不要按用例名特判。

## 最小输入

以下对象放入 `{"cases":[...]}` 中。正常对照给B提供草稿。缺口对照只把B的drafts与scores改成空字典，保持其余字段。

```json
{
  "id": "verify",
  "m": 2, "d": 2, "x": 1, "y": 2,
  "models": [{"id":"f","kind":"fixed","us":5}],
  "budgets": [6], "policies": ["global"],
  "requests": [
    {"id":"A","arrival_us":0,"limit":2,"private_target":"ab","method":"tree","depth":2,
     "drafts":{"":["a","x"]},"scores":{"":[["a",700],["x",300]]}},
    {"id":"B","arrival_us":0,"limit":2,"private_target":"cd","method":"tree","depth":2,
     "drafts":{"":["c"]},"scores":{"":[["c",900]]}}
  ]
}
```

每项从同一份未改动的原始仿真重新取副本。仅在global的SD试验改变相应事件顺序，按该场实际顺序从1重新编号，保留时间、字段、输入、注册及表内容，重算事件数与文件摘要。分别执行 `python -S experiments/E008/check.py <run> --config <cfg>` 和 `python -m specsim.e008 --events <run>/events.jsonl --output-dir <fresh>`，记录两端独立判定。不能被摘要错误、输出目录已存在等无关错误挡在入口。

## A0.1　兄弟发布与缺口清理

- 正常场中，2µs时先有A的draft_read，随后两条pending。保持draft_read.nodes、后继选择以及全部节点身份不变，只交换两条兄弟pending。缺口场中也这样测。两端都应通过。当前纯事件端在原序号15处报unexpected path。
- 正常场10µs时，A在commit之后的两条兄弟retire互换，双方已通过，保留作对照。
- 缺口场2µs时只发生一次D，A两个候选已发布，B缺草稿。只交换A在discard之后、stop之前的两条retire，discard及其selected顺序均不变。两端应通过。当前纯事件端在原序号20处报unexpected path。
- 建议对照 `specsim/batch_stats.py` 中 `Audit.draft`、`Audit.commit` 和 `Audit.run` 的不同匹配规则及 `specsim/flow_replay.py` 的独立分组。保留原始候选清单作为节点身份、选择、discard引用及表格的稳定顺序。按实际事件顺序检查父节点已发布，核销同一工作、请求和轮次下的具体路径与节点，确保没有重复、遗漏或跨请求替代。
- 在正例中逐字节对比全部九张重放表，并让独立输入核查通过原十三表。补测交换后两个请求交错、同根三名兄弟、同请求另有父子链以及同刻存在新到达。多个请求交错不得跨越原有全局屏障。

## A0.2　负例和错误定位

- 分别构造子先于父、重复或遗漏pending及retire、同节点ID错误路径、错误生产者或轮次、跨请求替代、prepared早于发布完成、正常退休早于提交、缺口退休早于discard、清理晚于stop及已停止后再次提交。两端都要拒绝，并保留原有跨请求独立顺序正例。
- 输入核查在重复retire时目前会把下层缺少位置的异常回退为 `seq 1 step 0 request None work None scenario`。保留拒绝能力，尽量在第一次发现冲突时报告场景、真实seq、step、请求、生产者或节点和原因。缺失时指向已确定的下一道业务屏障，避免伪造缺失项序号。

## 验收与交付

以两套干净锁定环境复跑现有1,536项和新增回归，使用前两轮的哈希种子。复核原88项历史、112项E008及33项R1稳定清单，保留历史证据版本。附修复前后最小输入与变换脚本、两端判定、九表对比、完整SHA、固定链接和仓库外带摘要的审查包。工作完成推送到 `exp/e009` 并核对远端。不要移动 `exp/e008` 或 `main`。若仅收到本说明，完成A0后交付并停止。E009研究阶段按后续正式任务书执行。
