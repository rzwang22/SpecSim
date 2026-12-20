# E010 实测表

由 experiments/E010/report.py 直接读取 [归档](../results/E010/data/)，时间单位为虚拟 µs。下表按流、桶、时限、模式定位，每行可通过 runs.csv 找到完整 case_id。同一输入切换目标或模式会重复出现，不能当作独立随机样本。

## 覆盖范围

fee 单列。预测按动作与参与者计，同一 token 可在多次决策中出现。误报按时指预测按时却超期。其反向为误报超期。未选动作没有结果。

| 组 | 场数 | 独立AR | 决策 | 有效配对 | 全部配对 | 预测 | 已选 | 误报按时 | 误报超期 | 截尾 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| c1 | 96 | 32 | 162 | 160 | 160 | 428 | 112 | 0 | 0 | 0 |
| c2 | 72 | 24 | 221 | 120 | 120 | 314 | 106 | 4 | 0 | 0 |
| c3 | 72 | 24 | 225 | 120 | 120 | 594 | 188 | 36 | 0 | 0 |
| c4 | 39 | 13 | 283 | 65 | 65 | 586 | 160 | 4 | 0 | 0 |
| c5 | 144 | 48 | 9133 | 240 | 240 | 18113 | 6953 | 114 | 0 | 0 |
| fee | 48 | 16 | 82 | 80 | 80 | 116 | 44 | 0 | 0 | 0 |
| C1–C5 | 423 | 141 | 10024 | 705 | 705 | 20035 | 7519 | 158 | 0 | 0 |

## 达标人数的配对方向

各组分开计，含消融和反事实。每个对照单独计分母。最后两列为请求实例次数，跨模式或变体不去重。AR/deadline 行只比较两种 SD 与同规则 AR。

| 组 | 策略 | 参照 | 增 | 平 | 减 | 有效配对 | 救回 | 新增违约 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| c1 | deadline | fill | 3 | 9 | 0 | 12 | 3 | 0 |
| c1 | deadline | split | 3 | 9 | 0 | 12 | 3 | 0 |
| c1 | deadline | split_guard | 3 | 9 | 0 | 12 | 3 | 0 |
| c1 | deadline | first_only | 0 | 12 | 0 | 12 | 0 | 0 |
| c1 | deadline | AR/deadline | 0 | 8 | 0 | 8 | 0 | 0 |
| c2 | deadline | fill | 2 | 7 | 0 | 9 | 2 | 0 |
| c2 | deadline | split | 2 | 7 | 0 | 9 | 2 | 0 |
| c2 | deadline | split_guard | 2 | 7 | 0 | 9 | 2 | 0 |
| c2 | deadline | first_only | 2 | 7 | 0 | 9 | 2 | 0 |
| c2 | deadline | AR/deadline | 0 | 4 | 2 | 6 | 0 | 2 |
| c3 | deadline | fill | 3 | 1 | 5 | 9 | 3 | 11 |
| c3 | deadline | split | 3 | 1 | 5 | 9 | 3 | 11 |
| c3 | deadline | split_guard | 3 | 1 | 5 | 9 | 3 | 11 |
| c3 | deadline | first_only | 5 | 4 | 0 | 9 | 7 | 0 |
| c3 | deadline | AR/deadline | 0 | 0 | 6 | 6 | 0 | 17 |
| c4 | deadline | fill | 3 | 0 | 0 | 3 | 25 | 2 |
| c4 | deadline | split | 0 | 3 | 0 | 3 | 0 | 0 |
| c4 | deadline | split_guard | 2 | 1 | 0 | 3 | 16 | 0 |
| c4 | deadline | first_only | 0 | 3 | 0 | 3 | 0 | 0 |
| c4 | deadline | AR/deadline | 0 | 0 | 2 | 2 | 0 | 2 |
| c5 | deadline | fill | 1 | 15 | 2 | 18 | 2 | 4 |
| c5 | deadline | split | 0 | 17 | 1 | 18 | 0 | 2 |
| c5 | deadline | split_guard | 1 | 15 | 2 | 18 | 2 | 4 |
| c5 | deadline | first_only | 0 | 18 | 0 | 18 | 0 | 0 |
| c5 | deadline | AR/deadline | 2 | 6 | 4 | 12 | 4 | 14 |
| fee | deadline | fill | 0 | 6 | 0 | 6 | 0 | 0 |
| fee | deadline | split | 0 | 6 | 0 | 6 | 0 | 0 |
| fee | deadline | split_guard | 0 | 6 | 0 | 6 | 0 | 0 |
| fee | deadline | first_only | 0 | 6 | 0 | 6 | 0 | 0 |
| fee | deadline | AR/deadline | 0 | 4 | 0 | 4 | 0 | 0 |
| C1–C5 | deadline | AR/deadline | 2 | 18 | 14 | 34 | 4 | 35 |
| C1–C5 | deadline | fill | 12 | 32 | 7 | 51 | 35 | 17 |
| C1–C5 | deadline | first_only | 7 | 44 | 0 | 51 | 9 | 0 |
| C1–C5 | deadline | split | 8 | 37 | 6 | 51 | 8 | 13 |
| C1–C5 | deadline | split_guard | 11 | 33 | 7 | 51 | 26 | 15 |

## C5 同流异质请求

首次分歧按共同前缀给出时刻及 split→deadline。分叉后在 deadline 自己的每个实际边界用原报价最小化 (J,−a)，列出不同次数/边界总数。少接指 a<u。受影响指达标状态、等待、TTFT 或响应至少一项改变。

| 条件 | Δ达标 | 救回 | 新违约 | 首次分歧 | 局部变化 | 少接 | 受影响 | 请求ID | Δ均响 | Δ排空 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mixed/bins/wide/ar_single | 0 | — | — | — | 0/65 | 0 | 0 | — | 0 | 0 |
| mixed/bins/wide/trim | 0 | — | — | — | 0/28 | 0 | 0 | — | 0 | 0 |
| mixed/bins/wide/efficiency | 0 | — | — | — | 0/33 | 0 | 0 | — | 0 | 0 |
| mixed/bins/uniform/ar_single | 0 | — | — | 72 (2→0) | 29/83 | 30 | 28 | Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q24,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | -0.861 | 4 |
| mixed/bins/uniform/trim | 0 | — | — | — | 0/28 | 0 | 0 | — | 0 | 0 |
| mixed/bins/uniform/efficiency | 0 | — | — | 288 (2→1) | 1/33 | 1 | 3 | Q11,Q12,Q16 | -0.056 | 0 |
| mixed/bins/tiered/ar_single | 0 | — | — | 72 (2→0) | 74/111 | 78 | 28 | Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q24,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | -0.75 | 22 |
| mixed/bins/tiered/trim | 0 | — | — | — | 0/28 | 0 | 0 | — | 0 | 0 |
| mixed/bins/tiered/efficiency | 0 | — | — | 144 (2→0) | 2/33 | 2 | 25 | Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | 2.222 | 2 |
| mixed/no4/wide/ar_single | 0 | — | — | — | 0/118 | 102 | 0 | — | 0 | 0 |
| mixed/no4/wide/trim | 0 | — | — | — | 0/28 | 0 | 0 | — | 0 | 0 |
| mixed/no4/wide/efficiency | 0 | — | — | — | 0/34 | 1 | 0 | — | 0 | 0 |
| mixed/no4/uniform/ar_single | 0 | — | — | 240 (1→0) | 9/127 | 111 | 4 | Q12,Q16,Q30,Q32 | -0.25 | 2 |
| mixed/no4/uniform/trim | 0 | — | — | 144 (2→0) | 26/40 | 27 | 29 | Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q25,Q24,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | 4.611 | 46 |
| mixed/no4/uniform/efficiency | 0 | — | — | 96 (3→1) | 27/45 | 29 | 27 | Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | 33.611 | 96 |
| mixed/no4/tiered/ar_single | 0 | — | — | 240 (1→0) | 9/127 | 111 | 4 | Q12,Q16,Q30,Q32 | -0.25 | 2 |
| mixed/no4/tiered/trim | -2 | — | Q9,Q25 | 0 (4→2) | 25/40 | 27 | 36 | Q4,Q5,Q3,Q9,Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q21,Q26,Q23,Q25,Q24,Q27,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | 0.167 | 46 |
| mixed/no4/tiered/efficiency | 0 | — | — | 0 (4→2) | 28/45 | 30 | 32 | Q4,Q3,Q9,Q8,Q7,Q1,Q2,Q6,Q0,Q17,Q14,Q10,Q13,Q15,Q11,Q12,Q16,Q26,Q23,Q25,Q19,Q20,Q22,Q18,Q29,Q31,Q28,Q33,Q35,Q34,Q30,Q32 | 34.944 | 108 |

## 实际执行与交付

decisions 与 slo_tokens。相同交付时刻向量合列 ID。相同时间重复表示一次提交多位。行数列每轮按逻辑行/physical_rows 列示。

| 条件 | 规则 | 达标 | 动作 | 行数 | 逐位交付 |
| --- | --- | --- | --- | --- | --- |
| four/base/equal/ar_single | fill | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/equal/ar_single | split | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/equal/ar_single | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/equal/ar_single | first_only | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/equal/ar_single | deadline | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/equal/trim | fill | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/trim | split | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/trim | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/trim | first_only | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/trim | deadline | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/efficiency | fill | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/efficiency | split | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/efficiency | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/efficiency | first_only | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/equal/efficiency | deadline | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/ar_single | fill | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tight/ar_single | split | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tight/ar_single | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tight/ar_single | first_only | 4/4 | 2,2 | 2/2,2/2 | A,B 5 · C,D 10 |
| four/base/tight/ar_single | deadline | 4/4 | 2,2 | 2/2,2/2 | A,B 5 · C,D 10 |
| four/base/tight/trim | fill | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/trim | split | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/trim | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/trim | first_only | 4/4 | 1,3 | 1/1,3/4 | A 5 · B,C,D 16 |
| four/base/tight/trim | deadline | 4/4 | 1,3 | 1/1,3/4 | A 5 · B,C,D 16 |
| four/base/tight/efficiency | fill | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/efficiency | split | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/efficiency | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tight/efficiency | first_only | 4/4 | 1,3 | 1/1,3/4 | A 5 · B,C,D 16 |
| four/base/tight/efficiency | deadline | 4/4 | 1,3 | 1/1,3/4 | A 5 · B,C,D 16 |
| four/base/tail/ar_single | fill | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tail/ar_single | split | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tail/ar_single | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tail/ar_single | first_only | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tail/ar_single | deadline | 3/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/tail/trim | fill | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/trim | split | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/trim | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/trim | first_only | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/trim | deadline | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/efficiency | fill | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/efficiency | split | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/efficiency | split_guard | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/efficiency | first_only | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/tail/efficiency | deadline | 3/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/ar_single | fill | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/wide/ar_single | split | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/wide/ar_single | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/wide/ar_single | first_only | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/wide/ar_single | deadline | 4/4 | 4 | 4/4 | A,B,C,D 9 |
| four/base/wide/trim | fill | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/trim | split | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/trim | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/trim | first_only | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/trim | deadline | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/efficiency | fill | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/efficiency | split | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/efficiency | split_guard | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/efficiency | first_only | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| four/base/wide/efficiency | deadline | 4/4 | 4 | 4/4 | A,B,C,D 11 |
| resident/base/relaxed/ar_single | fill | 4/4 | 1,0,3 | 1/1,1/1,3/4 | A 3,6 · B,C,D 15 |
| resident/base/relaxed/ar_single | split | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/relaxed/ar_single | split_guard | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/relaxed/ar_single | first_only | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/relaxed/ar_single | deadline | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/relaxed/trim | fill | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/trim | split | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/trim | split_guard | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/trim | first_only | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/trim | deadline | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/efficiency | fill | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/efficiency | split | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/efficiency | split_guard | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/efficiency | first_only | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/relaxed/efficiency | deadline | 4/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/ar_single | fill | 4/4 | 1,0,3 | 1/1,1/1,3/4 | A 3,6 · B,C,D 15 |
| resident/base/strict/ar_single | split | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/strict/ar_single | split_guard | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/strict/ar_single | first_only | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/strict/ar_single | deadline | 4/4 | 1,0,2,1 | 1/1,1/1,2/2,1/1 | A 3,6 · B,C 11 · D 14 |
| resident/base/strict/trim | fill | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/trim | split | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/trim | split_guard | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/trim | first_only | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/trim | deadline | 4/4 | 1,0,3 | 1/1,1/1,3/4 | A 5,10 · B,C,D 21 |
| resident/base/strict/efficiency | fill | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/efficiency | split | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/efficiency | split_guard | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/efficiency | first_only | 3/4 | 1,3 | 1/1,4/4 | A 5,16 · B,C,D 16 |
| resident/base/strict/efficiency | deadline | 4/4 | 1,0,3 | 1/1,1/1,3/4 | A 5,10 · B,C,D 21 |
| multiple/base/strict/ar_single | fill | 4/4 | 1,0,3 | 1/1,1/1,4/4 | A 3,6,15 · B,C,D 15 |
| multiple/base/strict/ar_single | split | 4/4 | 1,0,3 | 1/1,1/1,4/4 | A 3,6,15 · B,C,D 15 |
| multiple/base/strict/ar_single | split_guard | 4/4 | 1,0,3 | 1/1,1/1,4/4 | A 3,6,15 · B,C,D 15 |
| multiple/base/strict/ar_single | first_only | 4/4 | 1,0,3 | 1/1,1/1,4/4 | A 3,6,15 · B,C,D 15 |
| multiple/base/strict/ar_single | deadline | 4/4 | 1,0,3 | 1/1,1/1,4/4 | A 3,6,15 · B,C,D 15 |
| multiple/base/strict/trim | fill | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/trim | split | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/trim | split_guard | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/trim | first_only | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/trim | deadline | 3/4 | 1,1,2 | 2/2,2/2,2/2 | A 7,7,14 · B 14 · C,D 21 |
| multiple/base/strict/efficiency | fill | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/efficiency | split | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/efficiency | split_guard | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/efficiency | first_only | 3/4 | 1,3 | 2/2,4/4 | A 7,7,18 · B,C,D 18 |
| multiple/base/strict/efficiency | deadline | 3/4 | 1,1,2 | 2/2,2/2,2/2 | A 7,7,14 · B 14 · C,D 21 |
| tree/base/tight/ar_single | fill | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| tree/base/tight/ar_single | split | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| tree/base/tight/ar_single | split_guard | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| tree/base/tight/ar_single | first_only | 3/4 | 2,2,0 | 2/2,4/4,2/2 | A,B 5,14 · C,D 14,19 |
| tree/base/tight/ar_single | deadline | 4/4 | 2,0,2,0 | 2/2,2/2,2/2,2/2 | A,B 5,10 · C,D 15,20 |
| tree/base/tight/trim | fill | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/trim | split | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/trim | split_guard | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/trim | first_only | 0/4 | 1,3 | 2/2,6/8 | A 7,7 · B,C,D 26,26 |
| tree/base/tight/trim | deadline | 0/4 | 1,3 | 2/2,6/8 | A 7,7 · B,C,D 26,26 |
| tree/base/tight/efficiency | fill | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/efficiency | split | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/efficiency | split_guard | 3/4 | 4 | 8/8 | A,B,C,D 19,19 |
| tree/base/tight/efficiency | first_only | 3/4 | 1,3,0 | 2/2,4/4,2/2 | A 7,7 · B 18,18 · C,D 18,25 |
| tree/base/tight/efficiency | deadline | 3/4 | 1,3,0 | 2/2,4/4,2/2 | A 7,7 · B 18,18 · C,D 18,25 |
| empty/base/tight/ar_single | fill | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| empty/base/tight/ar_single | split | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| empty/base/tight/ar_single | split_guard | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| empty/base/tight/ar_single | first_only | 3/4 | 2,2,0 | 2/2,4/4,2/2 | A,B 5,14 · C,D 14,19 |
| empty/base/tight/ar_single | deadline | 4/4 | 2,0,2,0 | 2/2,2/2,2/2,2/2 | A,B 5,10 · C,D 15,20 |
| empty/base/tight/trim | fill | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/trim | split | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/trim | split_guard | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/trim | first_only | 0/4 | 1,3,0 | 1/1,4/4,3/4 | A 5,16 · B,C,D 16,27 |
| empty/base/tight/trim | deadline | 2/4 | 1,1,1,0,1,0 | 1/1,2/2,2/2,1/1,1/1,1/1 | A 5,12 · B 12,19 · C 19,24 · D 29,34 |
| empty/base/tight/efficiency | fill | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/efficiency | split | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/efficiency | split_guard | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 11,22 |
| empty/base/tight/efficiency | first_only | 0/4 | 1,3,0 | 1/1,4/4,3/4 | A 5,16 · B,C,D 16,27 |
| empty/base/tight/efficiency | deadline | 2/4 | 1,1,1,0,1,0 | 1/1,2/2,2/2,1/1,1/1,1/1 | A 5,12 · B 12,19 · C 19,24 · D 29,34 |
| private/base/tight/ar_single | fill | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| private/base/tight/ar_single | split | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| private/base/tight/ar_single | split_guard | 3/4 | 4,0 | 4/4,4/4 | A,B,C,D 9,18 |
| private/base/tight/ar_single | first_only | 3/4 | 2,2,0 | 2/2,4/4,2/2 | A,B 5,14 · C,D 14,19 |
| private/base/tight/ar_single | deadline | 4/4 | 2,0,2,0 | 2/2,2/2,2/2,2/2 | A,B 5,10 · C,D 15,20 |
| private/base/tight/trim | fill | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/trim | split | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/trim | split_guard | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/trim | first_only | 0/4 | 1,3 | 2/2,7/8 | A 7,26 · B,C,D 26,26 |
| private/base/tight/trim | deadline | 0/4 | 1,3 | 2/2,7/8 | A 7,26 · B,C,D 26,26 |
| private/base/tight/efficiency | fill | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/efficiency | split | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/efficiency | split_guard | 3/4 | 4,0 | 8/8,1/1 | A 19,24 · B,C,D 19,19 |
| private/base/tight/efficiency | first_only | 0/4 | 1,3,0 | 2/2,4/4,3/4 | A 7,18 · B,C,D 18,29 |
| private/base/tight/efficiency | deadline | 0/4 | 1,3,0 | 2/2,4/4,3/4 | A 7,18 · B,C,D 18,29 |
| long/base/long/ar_single | fill | 0/9 | 8,0,1 | 8/8,8/8,9/16 | R0,R1,R2,R3,R4,R5,R6,R7 17,34,67 · L 67 |
| long/base/long/ar_single | split | 9/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 17,34,51 · L 54 |
| long/base/long/ar_single | split_guard | 9/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 17,34,51 · L 54 |
| long/base/long/ar_single | first_only | 9/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 17,34,51 · L 54 |
| long/base/long/ar_single | deadline | 9/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 17,34,51 · L 54 |
| long/base/long/trim | fill | 1/9 | 8,1,0 | 8/8,9/16,8/8 | R0,R1,R2,R3,R4,R5,R6,R7 19,54,73 · L 54 |
| long/base/long/trim | split | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| long/base/long/trim | split_guard | 0/9 | 8,0,1 | 8/8,8/8,9/16 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,73 · L 73 |
| long/base/long/trim | first_only | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| long/base/long/trim | deadline | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| long/base/long/efficiency | fill | 1/9 | 8,1,0 | 8/8,9/16,8/8 | R0,R1,R2,R3,R4,R5,R6,R7 19,54,73 · L 54 |
| long/base/long/efficiency | split | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| long/base/long/efficiency | split_guard | 0/9 | 8,0,1 | 8/8,8/8,9/16 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,73 · L 73 |
| long/base/long/efficiency | first_only | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| long/base/long/efficiency | deadline | 8/9 | 8,0,0,1 | 8/8,8/8,8/8,1/1 | R0,R1,R2,R3,R4,R5,R6,R7 19,38,57 · L 62 |
| cost/bins/wide/ar_single | fill | 3/3 | 3 | 3/4 | A,B,C 9 |
| cost/bins/wide/ar_single | split | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/bins/wide/ar_single | split_guard | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/bins/wide/ar_single | first_only | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/bins/wide/ar_single | deadline | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/bins/wide/trim | fill | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/trim | split | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/trim | split_guard | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/trim | first_only | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/trim | deadline | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/efficiency | fill | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/efficiency | split | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/efficiency | split_guard | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/efficiency | first_only | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/bins/wide/efficiency | deadline | 3/3 | 3 | 3/4 | A,B,C 16 |
| cost/no4/wide/ar_single | fill | 3/3 | 3 | 3/8 | A,B,C 17 |
| cost/no4/wide/ar_single | split | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/no4/wide/ar_single | split_guard | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/no4/wide/ar_single | first_only | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/no4/wide/ar_single | deadline | 3/3 | 2,1 | 2/2,1/1 | A,B 5 · C 8 |
| cost/no4/wide/trim | fill | 3/3 | 3 | 3/8 | A,B,C 24 |
| cost/no4/wide/trim | split | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/trim | split_guard | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/trim | first_only | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/trim | deadline | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/efficiency | fill | 3/3 | 3 | 3/8 | A,B,C 24 |
| cost/no4/wide/efficiency | split | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/efficiency | split_guard | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/efficiency | first_only | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |
| cost/no4/wide/efficiency | deadline | 3/3 | 2,1 | 2/2,1/1 | A,B 12 · C 22 |

## C4 逐人代价

从 requests 和 slo_tokens 关联，按交付顺序列出超期量。

| 模式 | 规则 | ID | 达标 | 等待 | TTFT | 交付 | 迟到 | 响应 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ar_single | fill | R0 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R1 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R2 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R3 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R4 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R5 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R6 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | R7 | 0 | 0 | 17 | 17,34,67 | 0,0,10 | 67 |
| ar_single | fill | L | 0 | 15 | 48 | 67 | 8 | 48 |
| ar_single | split | R0 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R1 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R2 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R3 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R4 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R5 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R6 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | R7 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split | L | 1 | 32 | 35 | 54 | 0 | 35 |
| ar_single | split_guard | R0 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R1 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R2 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R3 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R4 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R5 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R6 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | R7 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | split_guard | L | 1 | 32 | 35 | 54 | 0 | 35 |
| ar_single | first_only | R0 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R1 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R2 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R3 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R4 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R5 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R6 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | R7 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | first_only | L | 1 | 32 | 35 | 54 | 0 | 35 |
| ar_single | deadline | R0 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R1 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R2 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R3 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R4 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R5 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R6 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | R7 | 1 | 0 | 17 | 17,34,51 | 0,0,0 | 51 |
| ar_single | deadline | L | 1 | 32 | 35 | 54 | 0 | 35 |
| trim | fill | R0 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R1 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R2 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R3 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R4 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R5 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R6 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | R7 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| trim | fill | L | 1 | 0 | 35 | 54 | 0 | 35 |
| trim | split | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | split | L | 0 | 38 | 43 | 62 | 3 | 43 |
| trim | split_guard | R0 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R1 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R2 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R3 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R4 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R5 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R6 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | R7 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| trim | split_guard | L | 0 | 19 | 54 | 73 | 14 | 54 |
| trim | first_only | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | first_only | L | 0 | 38 | 43 | 62 | 3 | 43 |
| trim | deadline | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| trim | deadline | L | 0 | 38 | 43 | 62 | 3 | 43 |
| efficiency | fill | R0 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R1 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R2 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R3 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R4 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R5 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R6 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | R7 | 0 | 0 | 19 | 19,54,73 | 0,16,16 | 73 |
| efficiency | fill | L | 1 | 0 | 35 | 54 | 0 | 35 |
| efficiency | split | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | split | L | 0 | 38 | 43 | 62 | 3 | 43 |
| efficiency | split_guard | R0 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R1 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R2 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R3 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R4 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R5 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R6 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | R7 | 0 | 0 | 19 | 19,38,73 | 0,0,16 | 73 |
| efficiency | split_guard | L | 0 | 19 | 54 | 73 | 14 | 54 |
| efficiency | first_only | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | first_only | L | 0 | 38 | 43 | 62 | 3 | 43 |
| efficiency | deadline | R0 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R1 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R2 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R3 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R4 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R5 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R6 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | R7 | 1 | 0 | 19 | 19,38,57 | 0,0,0 | 57 |
| efficiency | deadline | L | 0 | 38 | 43 | 62 | 3 | 43 |

## 逐流事后最佳固定上限

fixed 与 runs。每格为达标人数/排空，依次为 1 到 m。fill 仅计一次。各自保留所有并列上限。在线决策不读取这里的结果。

| 条件 | 固定上限序列 | 最多达标 | 上限 | 最短排空 | 上限 |
| --- | --- | --- | --- | --- | --- |
| four/base/equal/ar_single | 4/12 · 4/10 · 4/12 · 4/9 | 4 | 1,2,3,4 | 9 | 4 |
| four/base/equal/trim | 4/20 · 4/14 · 4/16 · 4/11 | 4 | 1,2,3,4 | 11 | 4 |
| four/base/equal/efficiency | 4/20 · 4/14 · 4/16 · 4/11 | 4 | 1,2,3,4 | 11 | 4 |
| four/base/tight/ar_single | 4/12 · 4/10 · 3/12 · 3/9 | 4 | 1,2 | 9 | 4 |
| four/base/tight/trim | 4/20 · 3/14 · 3/16 · 3/11 | 4 | 1 | 11 | 4 |
| four/base/tight/efficiency | 4/20 · 3/14 · 3/16 · 3/11 | 4 | 1 | 11 | 4 |
| four/base/tail/ar_single | 3/12 · 3/10 · 3/12 · 3/9 | 3 | 1,2,3,4 | 9 | 4 |
| four/base/tail/trim | 3/20 · 3/14 · 3/16 · 3/11 | 3 | 1,2,3,4 | 11 | 4 |
| four/base/tail/efficiency | 3/20 · 3/14 · 3/16 · 3/11 | 3 | 1,2,3,4 | 11 | 4 |
| four/base/wide/ar_single | 4/12 · 4/10 · 4/12 · 4/9 | 4 | 1,2,3,4 | 9 | 4 |
| four/base/wide/trim | 4/20 · 4/14 · 4/16 · 4/11 | 4 | 1,2,3,4 | 11 | 4 |
| four/base/wide/efficiency | 4/20 · 4/14 · 4/16 · 4/11 | 4 | 1,2,3,4 | 11 | 4 |
| resident/base/relaxed/ar_single | 4/15 · 4/14 · 4/15 · 4/15 | 4 | 1,2,3,4 | 14 | 2 |
| resident/base/relaxed/trim | 4/25 · 4/19 · 4/21 · 4/16 | 4 | 1,2,3,4 | 16 | 4 |
| resident/base/relaxed/efficiency | 4/25 · 4/19 · 4/21 · 4/16 | 4 | 1,2,3,4 | 16 | 4 |
| resident/base/strict/ar_single | 4/15 · 4/14 · 4/15 · 4/15 | 4 | 1,2,3,4 | 14 | 2 |
| resident/base/strict/trim | 4/25 · 3/19 · 3/21 · 3/16 | 4 | 1 | 16 | 4 |
| resident/base/strict/efficiency | 4/25 · 3/19 · 3/21 · 3/16 | 4 | 1 | 16 | 4 |
| multiple/base/strict/ar_single | 4/18 · 4/16 · 4/18 · 4/15 | 4 | 1,2,3,4 | 15 | 4 |
| multiple/base/strict/trim | 2/27 · 3/21 · 3/23 · 3/18 | 3 | 2,3,4 | 18 | 4 |
| multiple/base/strict/efficiency | 2/27 · 3/21 · 3/23 · 3/18 | 3 | 2,3,4 | 18 | 4 |
| tree/base/tight/ar_single | 3/24 · 4/20 · 2/24 · 3/18 | 4 | 2 | 18 | 4 |
| tree/base/tight/trim | 1/28 · 1/22 · 2/26 · 3/19 | 3 | 4 | 19 | 4 |
| tree/base/tight/efficiency | 1/28 · 1/22 · 2/22 · 3/19 | 3 | 4 | 19 | 4 |
| empty/base/tight/ar_single | 3/24 · 4/20 · 2/24 · 3/18 | 4 | 2 | 18 | 4 |
| empty/base/tight/trim | 2/40 · 1/28 · 2/32 · 3/22 | 3 | 4 | 22 | 4 |
| empty/base/tight/efficiency | 2/40 · 1/28 · 2/32 · 3/22 | 3 | 4 | 22 | 4 |
| private/base/tight/ar_single | 3/24 · 4/20 · 2/24 · 3/18 | 4 | 2 | 18 | 4 |
| private/base/tight/trim | 1/33 · 1/29 · 2/30 · 3/24 | 3 | 4 | 24 | 4 |
| private/base/tight/efficiency | 1/33 · 2/30 · 2/29 · 3/24 | 3 | 4 | 24 | 4 |
| long/base/long/ar_single | 2/75 · 2/63 · 3/73 · 5/57 · 5/78 · 6/70 · 8/62 · 9/54 · 0/67 | 9 | 8 | 54 | 8 |
| long/base/long/trim | 1/125 · 2/89 · 3/91 · 4/71 · 5/90 · 6/82 · 7/74 · 8/62 · 1/73 | 8 | 8 | 62 | 8 |
| long/base/long/efficiency | 1/125 · 2/89 · 3/91 · 4/71 · 5/90 · 6/82 · 7/74 · 8/62 · 1/73 | 8 | 8 | 62 | 8 |
| mixed/bins/wide/ar_single | 36/5357 · 36/5301 · 36/5355 · 36/5272 | 36 | 1,2,3,4 | 5272 | 4 |
| mixed/bins/wide/trim | 36/5668 · 36/5520 · 36/5464 · 36/5498 | 36 | 1,2,3,4 | 5464 | 3 |
| mixed/bins/wide/efficiency | 36/5662 · 36/5490 · 36/5402 · 36/5378 | 36 | 1,2,3,4 | 5378 | 4 |
| mixed/bins/uniform/ar_single | 4/5357 · 6/5301 · 6/5355 · 8/5272 | 8 | 4 | 5272 | 4 |
| mixed/bins/uniform/trim | 2/5668 · 4/5520 · 6/5464 · 8/5498 | 8 | 4 | 5464 | 3 |
| mixed/bins/uniform/efficiency | 2/5662 · 4/5490 · 6/5402 · 8/5378 | 8 | 4 | 5378 | 4 |
| mixed/bins/tiered/ar_single | 4/5357 · 6/5301 · 8/5355 · 8/5272 | 8 | 3,4 | 5272 | 4 |
| mixed/bins/tiered/trim | 4/5668 · 2/5520 · 2/5464 · 4/5498 | 4 | 1,4 | 5464 | 3 |
| mixed/bins/tiered/efficiency | 4/5662 · 4/5490 · 2/5402 · 4/5378 | 4 | 1,2,4 | 5378 | 4 |
| mixed/no4/wide/ar_single | 36/5357 · 36/5301 · 36/5651 · 36/5496 | 36 | 1,2,3,4 | 5301 | 2 |
| mixed/no4/wide/trim | 36/5956 · 36/5552 · 36/5480 · 36/5506 | 36 | 1,2,3,4 | 5480 | 3 |
| mixed/no4/wide/efficiency | 36/5750 · 36/5528 · 36/5406 · 36/5384 | 36 | 1,2,3,4 | 5384 | 4 |
| mixed/no4/uniform/ar_single | 4/5357 · 6/5301 · 6/5651 · 8/5496 | 8 | 4 | 5301 | 2 |
| mixed/no4/uniform/trim | 2/5956 · 4/5552 · 6/5480 · 8/5506 | 8 | 4 | 5480 | 3 |
| mixed/no4/uniform/efficiency | 3/5750 · 4/5528 · 6/5406 · 8/5384 | 8 | 4 | 5384 | 4 |
| mixed/no4/tiered/ar_single | 4/5357 · 6/5301 · 2/5651 · 4/5496 | 6 | 2 | 5301 | 2 |
| mixed/no4/tiered/trim | 2/5956 · 2/5552 · 2/5480 · 4/5506 | 4 | 4 | 5480 | 3 |
| mixed/no4/tiered/efficiency | 4/5750 · 2/5528 · 2/5406 · 4/5384 | 4 | 1,4 | 5384 | 4 |
| cost/bins/wide/ar_single | 3/9 · 3/8 · 3/9 · 3/9 | 3 | 1,2,3,4 | 8 | 2 |
| cost/bins/wide/trim | 3/30 · 3/22 · 3/16 · 3/16 | 3 | 1,2,3,4 | 16 | 3,4 |
| cost/bins/wide/efficiency | 3/30 · 3/22 · 3/16 · 3/16 | 3 | 1,2,3,4 | 16 | 3,4 |
| cost/no4/wide/ar_single | 3/9 · 3/8 · 3/17 · 3/17 | 3 | 1,2,3,4 | 8 | 2 |
| cost/no4/wide/trim | 3/30 · 3/22 · 3/24 · 3/24 | 3 | 1,2,3,4 | 22 | 2 |
| cost/no4/wide/efficiency | 3/30 · 3/22 · 3/24 · 3/24 | 3 | 1,2,3,4 | 22 | 2 |

## 逐场指标

runs、slo 和 admission_requests。单 token 不进入 TPOT 分母。每场不足 20 人时最近秩 P95 可与最大值相同。末两列仅对有时限预测的策略有意义。小数只在展示时保留至多三位。

| 条件 | 规则 | 前缀 | TTFT | TPOT | 联合 | 均响 | P95 | 最大响应 | 排空 | 均TTFT | 最大等待 | 最大提交间隔 | 误报按时 | 误报超期 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four/base/equal/ar_single | fill | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/equal/ar_single | cap1 | 4/4 | 4/4 | — | 4/4 | 7.5 | 12 | 12 | 12 | 7.5 | 9 | — | 0 | 0 |
| four/base/equal/ar_single | cap2 | 4/4 | 4/4 | — | 4/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/equal/ar_single | cap3 | 4/4 | 4/4 | — | 4/4 | 9.75 | 12 | 12 | 12 | 9.75 | 9 | — | 0 | 0 |
| four/base/equal/ar_single | split | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/equal/ar_single | split_guard | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/equal/ar_single | first_only | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/equal/ar_single | deadline | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/equal/trim | fill | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/trim | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/equal/trim | cap2 | 4/4 | 4/4 | — | 4/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/equal/trim | cap3 | 4/4 | 4/4 | — | 4/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/equal/trim | split | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/trim | split_guard | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/trim | first_only | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/trim | deadline | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/efficiency | fill | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/efficiency | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/equal/efficiency | cap2 | 4/4 | 4/4 | — | 4/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/equal/efficiency | cap3 | 4/4 | 4/4 | — | 4/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/equal/efficiency | split | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/efficiency | split_guard | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/efficiency | first_only | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/equal/efficiency | deadline | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/ar_single | fill | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tight/ar_single | cap1 | 4/4 | 4/4 | — | 4/4 | 7.5 | 12 | 12 | 12 | 7.5 | 9 | — | 0 | 0 |
| four/base/tight/ar_single | cap2 | 4/4 | 4/4 | — | 4/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/tight/ar_single | cap3 | 3/4 | 3/4 | — | 3/4 | 9.75 | 12 | 12 | 12 | 9.75 | 9 | — | 0 | 0 |
| four/base/tight/ar_single | split | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tight/ar_single | split_guard | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tight/ar_single | first_only | 4/4 | 4/4 | — | 4/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/tight/ar_single | deadline | 4/4 | 4/4 | — | 4/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/tight/trim | fill | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/trim | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/tight/trim | cap2 | 3/4 | 3/4 | — | 3/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/tight/trim | cap3 | 3/4 | 3/4 | — | 3/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/tight/trim | split | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/trim | split_guard | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/trim | first_only | 4/4 | 4/4 | — | 4/4 | 13.25 | 16 | 16 | 16 | 13.25 | 5 | — | 0 | 0 |
| four/base/tight/trim | deadline | 4/4 | 4/4 | — | 4/4 | 13.25 | 16 | 16 | 16 | 13.25 | 5 | — | 0 | 0 |
| four/base/tight/efficiency | fill | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/efficiency | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/tight/efficiency | cap2 | 3/4 | 3/4 | — | 3/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/tight/efficiency | cap3 | 3/4 | 3/4 | — | 3/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/tight/efficiency | split | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/efficiency | split_guard | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tight/efficiency | first_only | 4/4 | 4/4 | — | 4/4 | 13.25 | 16 | 16 | 16 | 13.25 | 5 | — | 0 | 0 |
| four/base/tight/efficiency | deadline | 4/4 | 4/4 | — | 4/4 | 13.25 | 16 | 16 | 16 | 13.25 | 5 | — | 0 | 0 |
| four/base/tail/ar_single | fill | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tail/ar_single | cap1 | 3/4 | 3/4 | — | 3/4 | 7.5 | 12 | 12 | 12 | 7.5 | 9 | — | 0 | 0 |
| four/base/tail/ar_single | cap2 | 3/4 | 3/4 | — | 3/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/tail/ar_single | cap3 | 3/4 | 3/4 | — | 3/4 | 9.75 | 12 | 12 | 12 | 9.75 | 9 | — | 0 | 0 |
| four/base/tail/ar_single | split | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tail/ar_single | split_guard | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tail/ar_single | first_only | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tail/ar_single | deadline | 3/4 | 3/4 | — | 3/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/tail/trim | fill | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/trim | cap1 | 3/4 | 3/4 | — | 3/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/tail/trim | cap2 | 3/4 | 3/4 | — | 3/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/tail/trim | cap3 | 3/4 | 3/4 | — | 3/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/tail/trim | split | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/trim | split_guard | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/trim | first_only | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/trim | deadline | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/efficiency | fill | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/efficiency | cap1 | 3/4 | 3/4 | — | 3/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/tail/efficiency | cap2 | 3/4 | 3/4 | — | 3/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/tail/efficiency | cap3 | 3/4 | 3/4 | — | 3/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/tail/efficiency | split | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/efficiency | split_guard | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/efficiency | first_only | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/tail/efficiency | deadline | 3/4 | 3/4 | — | 3/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/ar_single | fill | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/wide/ar_single | cap1 | 4/4 | 4/4 | — | 4/4 | 7.5 | 12 | 12 | 12 | 7.5 | 9 | — | 0 | 0 |
| four/base/wide/ar_single | cap2 | 4/4 | 4/4 | — | 4/4 | 7.5 | 10 | 10 | 10 | 7.5 | 5 | — | 0 | 0 |
| four/base/wide/ar_single | cap3 | 4/4 | 4/4 | — | 4/4 | 9.75 | 12 | 12 | 12 | 9.75 | 9 | — | 0 | 0 |
| four/base/wide/ar_single | split | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/wide/ar_single | split_guard | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/wide/ar_single | first_only | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/wide/ar_single | deadline | 4/4 | 4/4 | — | 4/4 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| four/base/wide/trim | fill | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/trim | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/wide/trim | cap2 | 4/4 | 4/4 | — | 4/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/wide/trim | cap3 | 4/4 | 4/4 | — | 4/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/wide/trim | split | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/trim | split_guard | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/trim | first_only | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/trim | deadline | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/efficiency | fill | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/efficiency | cap1 | 4/4 | 4/4 | — | 4/4 | 12.5 | 20 | 20 | 20 | 12.5 | 15 | — | 0 | 0 |
| four/base/wide/efficiency | cap2 | 4/4 | 4/4 | — | 4/4 | 10.5 | 14 | 14 | 14 | 10.5 | 7 | — | 0 | 0 |
| four/base/wide/efficiency | cap3 | 4/4 | 4/4 | — | 4/4 | 12.25 | 16 | 16 | 16 | 12.25 | 11 | — | 0 | 0 |
| four/base/wide/efficiency | split | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/efficiency | split_guard | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/efficiency | first_only | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| four/base/wide/efficiency | deadline | 4/4 | 4/4 | — | 4/4 | 11 | 11 | 11 | 11 | 11 | 0 | — | 0 | 0 |
| resident/base/relaxed/ar_single | fill | 4/4 | 4/4 | 1/1 | 4/4 | 9 | 10 | 10 | 15 | 8.25 | 1 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 10 | 10 | 15 | 6 | 7 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | cap2 | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | cap3 | 4/4 | 4/4 | 1/1 | 4/4 | 9 | 10 | 10 | 15 | 8.25 | 1 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | split | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | split_guard | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | first_only | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/relaxed/ar_single | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/relaxed/trim | fill | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/trim | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 13.75 | 20 | 20 | 25 | 12.5 | 15 | 5 | 0 | 0 |
| resident/base/relaxed/trim | cap2 | 4/4 | 4/4 | 1/1 | 4/4 | 11.75 | 14 | 14 | 19 | 10 | 7 | 7 | 0 | 0 |
| resident/base/relaxed/trim | cap3 | 4/4 | 4/4 | 1/1 | 4/4 | 13.5 | 16 | 16 | 21 | 10.75 | 11 | 11 | 0 | 0 |
| resident/base/relaxed/trim | split | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/trim | split_guard | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/trim | first_only | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/trim | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | fill | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 13.75 | 20 | 20 | 25 | 12.5 | 15 | 5 | 0 | 0 |
| resident/base/relaxed/efficiency | cap2 | 4/4 | 4/4 | 1/1 | 4/4 | 11.75 | 14 | 14 | 19 | 10 | 7 | 7 | 0 | 0 |
| resident/base/relaxed/efficiency | cap3 | 4/4 | 4/4 | 1/1 | 4/4 | 13.5 | 16 | 16 | 21 | 10.75 | 11 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | split | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | split_guard | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | first_only | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/relaxed/efficiency | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/ar_single | fill | 4/4 | 4/4 | 1/1 | 4/4 | 9 | 10 | 10 | 15 | 8.25 | 1 | 3 | 0 | 0 |
| resident/base/strict/ar_single | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 10 | 10 | 15 | 6 | 7 | 3 | 0 | 0 |
| resident/base/strict/ar_single | cap2 | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/strict/ar_single | cap3 | 4/4 | 4/4 | 1/1 | 4/4 | 9 | 10 | 10 | 15 | 8.25 | 1 | 3 | 0 | 0 |
| resident/base/strict/ar_single | split | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/strict/ar_single | split_guard | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/strict/ar_single | first_only | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/strict/ar_single | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 6.75 | 9 | 9 | 14 | 6 | 6 | 3 | 0 | 0 |
| resident/base/strict/trim | fill | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/trim | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 13.75 | 20 | 20 | 25 | 12.5 | 15 | 5 | 0 | 0 |
| resident/base/strict/trim | cap2 | 3/4 | 4/4 | 0/1 | 3/4 | 11.75 | 14 | 14 | 19 | 10 | 7 | 7 | 0 | 0 |
| resident/base/strict/trim | cap3 | 3/4 | 4/4 | 0/1 | 3/4 | 13.5 | 16 | 16 | 21 | 10.75 | 11 | 11 | 0 | 0 |
| resident/base/strict/trim | split | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/trim | split_guard | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/trim | first_only | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/trim | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 14.5 | 16 | 16 | 21 | 13.25 | 5 | 5 | 0 | 0 |
| resident/base/strict/efficiency | fill | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/efficiency | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 13.75 | 20 | 20 | 25 | 12.5 | 15 | 5 | 0 | 0 |
| resident/base/strict/efficiency | cap2 | 3/4 | 4/4 | 0/1 | 3/4 | 11.75 | 14 | 14 | 19 | 10 | 7 | 7 | 0 | 0 |
| resident/base/strict/efficiency | cap3 | 3/4 | 4/4 | 0/1 | 3/4 | 13.5 | 16 | 16 | 21 | 10.75 | 11 | 11 | 0 | 0 |
| resident/base/strict/efficiency | split | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/efficiency | split_guard | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/efficiency | first_only | 3/4 | 4/4 | 0/1 | 3/4 | 12.25 | 16 | 16 | 16 | 9.5 | 0 | 11 | 0 | 0 |
| resident/base/strict/efficiency | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 14.5 | 16 | 16 | 21 | 13.25 | 5 | 5 | 0 | 0 |
| multiple/base/strict/ar_single | fill | 4/4 | 4/4 | 1/1 | 4/4 | 11.25 | 15 | 15 | 15 | 8.25 | 1 | 9 | 0 | 0 |
| multiple/base/strict/ar_single | cap1 | 4/4 | 4/4 | 1/1 | 4/4 | 9.75 | 13 | 13 | 18 | 8.25 | 10 | 3 | 0 | 0 |
| multiple/base/strict/ar_single | cap2 | 4/4 | 4/4 | 1/1 | 4/4 | 9.75 | 11 | 11 | 16 | 7.75 | 6 | 5 | 0 | 0 |
| multiple/base/strict/ar_single | cap3 | 4/4 | 4/4 | 1/1 | 4/4 | 12 | 15 | 15 | 18 | 9 | 10 | 9 | 0 | 0 |
| multiple/base/strict/ar_single | split | 4/4 | 4/4 | 1/1 | 4/4 | 11.25 | 15 | 15 | 15 | 8.25 | 1 | 9 | 0 | 0 |
| multiple/base/strict/ar_single | split_guard | 4/4 | 4/4 | 1/1 | 4/4 | 11.25 | 15 | 15 | 15 | 8.25 | 1 | 9 | 0 | 0 |
| multiple/base/strict/ar_single | first_only | 4/4 | 4/4 | 1/1 | 4/4 | 11.25 | 15 | 15 | 15 | 8.25 | 1 | 9 | 0 | 0 |
| multiple/base/strict/ar_single | deadline | 4/4 | 4/4 | 1/1 | 4/4 | 11.25 | 15 | 15 | 15 | 8.25 | 1 | 9 | 0 | 0 |
| multiple/base/strict/trim | fill | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/trim | cap1 | 2/4 | 2/4 | 1/1 | 2/4 | 15.75 | 22 | 22 | 27 | 14.5 | 17 | 5 | 0 | 0 |
| multiple/base/strict/trim | cap2 | 3/4 | 3/4 | 1/1 | 3/4 | 13.75 | 16 | 16 | 21 | 12 | 9 | 7 | 0 | 0 |
| multiple/base/strict/trim | cap3 | 3/4 | 3/4 | 1/1 | 3/4 | 15.5 | 18 | 18 | 23 | 12.75 | 13 | 11 | 0 | 0 |
| multiple/base/strict/trim | split | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/trim | split_guard | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/trim | first_only | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 1 | 0 |
| multiple/base/strict/trim | deadline | 3/4 | 3/4 | 1/1 | 3/4 | 13.75 | 16 | 16 | 21 | 12 | 9 | 7 | 1 | 0 |
| multiple/base/strict/efficiency | fill | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/efficiency | cap1 | 2/4 | 2/4 | 1/1 | 2/4 | 15.75 | 22 | 22 | 27 | 14.5 | 17 | 5 | 0 | 0 |
| multiple/base/strict/efficiency | cap2 | 3/4 | 3/4 | 1/1 | 3/4 | 13.75 | 16 | 16 | 21 | 12 | 9 | 7 | 0 | 0 |
| multiple/base/strict/efficiency | cap3 | 3/4 | 3/4 | 1/1 | 3/4 | 15.5 | 18 | 18 | 23 | 12.75 | 13 | 11 | 0 | 0 |
| multiple/base/strict/efficiency | split | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/efficiency | split_guard | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 0 | 0 |
| multiple/base/strict/efficiency | first_only | 3/4 | 3/4 | 1/1 | 3/4 | 14.25 | 18 | 18 | 18 | 11.5 | 2 | 11 | 1 | 0 |
| multiple/base/strict/efficiency | deadline | 3/4 | 3/4 | 1/1 | 3/4 | 13.75 | 16 | 16 | 21 | 12 | 9 | 7 | 1 | 0 |
| tree/base/tight/ar_single | fill | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| tree/base/tight/ar_single | cap1 | 3/4 | 3/4 | 4/4 | 3/4 | 15 | 24 | 24 | 24 | 12 | 18 | 3 | 0 | 0 |
| tree/base/tight/ar_single | cap2 | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| tree/base/tight/ar_single | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 19.5 | 24 | 24 | 24 | 12 | 18 | 9 | 0 | 0 |
| tree/base/tight/ar_single | split | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| tree/base/tight/ar_single | split_guard | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| tree/base/tight/ar_single | first_only | 3/4 | 4/4 | 2/4 | 2/4 | 16.5 | 19 | 19 | 19 | 9.5 | 5 | 9 | 0 | 0 |
| tree/base/tight/ar_single | deadline | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| tree/base/tight/trim | fill | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/trim | cap1 | 1/4 | 1/4 | 4/4 | 1/4 | 17.5 | 28 | 28 | 28 | 17.5 | 21 | — | 0 | 0 |
| tree/base/tight/trim | cap2 | 1/4 | 1/4 | 4/4 | 1/4 | 16.5 | 22 | 22 | 22 | 16.5 | 11 | — | 0 | 0 |
| tree/base/tight/trim | cap3 | 2/4 | 2/4 | 4/4 | 2/4 | 20.75 | 26 | 26 | 26 | 20.75 | 19 | — | 0 | 0 |
| tree/base/tight/trim | split | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/trim | split_guard | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/trim | first_only | 0/4 | 0/4 | 4/4 | 0/4 | 21.25 | 26 | 26 | 26 | 21.25 | 7 | — | 7 | 0 |
| tree/base/tight/trim | deadline | 0/4 | 0/4 | 4/4 | 0/4 | 21.25 | 26 | 26 | 26 | 21.25 | 7 | — | 7 | 0 |
| tree/base/tight/efficiency | fill | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/efficiency | cap1 | 1/4 | 1/4 | 4/4 | 1/4 | 17.5 | 28 | 28 | 28 | 17.5 | 21 | — | 0 | 0 |
| tree/base/tight/efficiency | cap2 | 1/4 | 1/4 | 4/4 | 1/4 | 16.5 | 22 | 22 | 22 | 16.5 | 11 | — | 0 | 0 |
| tree/base/tight/efficiency | cap3 | 2/4 | 2/4 | 2/4 | 0/4 | 19.25 | 22 | 22 | 22 | 13.75 | 11 | 11 | 0 | 0 |
| tree/base/tight/efficiency | split | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/efficiency | split_guard | 3/4 | 3/4 | 4/4 | 3/4 | 19 | 19 | 19 | 19 | 19 | 0 | — | 0 | 0 |
| tree/base/tight/efficiency | first_only | 3/4 | 3/4 | 2/4 | 1/4 | 18.75 | 25 | 25 | 25 | 15.25 | 7 | 7 | 1 | 0 |
| tree/base/tight/efficiency | deadline | 3/4 | 3/4 | 2/4 | 1/4 | 18.75 | 25 | 25 | 25 | 15.25 | 7 | 7 | 1 | 0 |
| empty/base/tight/ar_single | fill | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| empty/base/tight/ar_single | cap1 | 3/4 | 3/4 | 4/4 | 3/4 | 15 | 24 | 24 | 24 | 12 | 18 | 3 | 0 | 0 |
| empty/base/tight/ar_single | cap2 | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| empty/base/tight/ar_single | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 19.5 | 24 | 24 | 24 | 12 | 18 | 9 | 0 | 0 |
| empty/base/tight/ar_single | split | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| empty/base/tight/ar_single | split_guard | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| empty/base/tight/ar_single | first_only | 3/4 | 4/4 | 2/4 | 2/4 | 16.5 | 19 | 19 | 19 | 9.5 | 5 | 9 | 0 | 0 |
| empty/base/tight/ar_single | deadline | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| empty/base/tight/trim | fill | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/trim | cap1 | 2/4 | 2/4 | 4/4 | 2/4 | 25 | 40 | 40 | 40 | 20 | 30 | 5 | 0 | 0 |
| empty/base/tight/trim | cap2 | 1/4 | 1/4 | 0/4 | 0/4 | 21 | 28 | 28 | 28 | 14 | 14 | 7 | 0 | 0 |
| empty/base/tight/trim | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 24.5 | 32 | 32 | 32 | 15 | 22 | 11 | 0 | 0 |
| empty/base/tight/trim | split | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/trim | split_guard | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/trim | first_only | 0/4 | 4/4 | 0/4 | 0/4 | 24.25 | 27 | 27 | 27 | 13.25 | 5 | 11 | 0 | 0 |
| empty/base/tight/trim | deadline | 2/4 | 3/4 | 2/4 | 1/4 | 22.25 | 34 | 34 | 34 | 16.25 | 24 | 7 | 2 | 0 |
| empty/base/tight/efficiency | fill | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/efficiency | cap1 | 2/4 | 2/4 | 4/4 | 2/4 | 25 | 40 | 40 | 40 | 20 | 30 | 5 | 0 | 0 |
| empty/base/tight/efficiency | cap2 | 1/4 | 1/4 | 0/4 | 0/4 | 21 | 28 | 28 | 28 | 14 | 14 | 7 | 0 | 0 |
| empty/base/tight/efficiency | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 24.5 | 32 | 32 | 32 | 15 | 22 | 11 | 0 | 0 |
| empty/base/tight/efficiency | split | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/efficiency | split_guard | 3/4 | 3/4 | 0/4 | 0/4 | 22 | 22 | 22 | 22 | 11 | 0 | 11 | 0 | 0 |
| empty/base/tight/efficiency | first_only | 0/4 | 4/4 | 0/4 | 0/4 | 24.25 | 27 | 27 | 27 | 13.25 | 5 | 11 | 0 | 0 |
| empty/base/tight/efficiency | deadline | 2/4 | 3/4 | 2/4 | 1/4 | 22.25 | 34 | 34 | 34 | 16.25 | 24 | 7 | 2 | 0 |
| private/base/tight/ar_single | fill | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| private/base/tight/ar_single | cap1 | 3/4 | 3/4 | 4/4 | 3/4 | 15 | 24 | 24 | 24 | 12 | 18 | 3 | 0 | 0 |
| private/base/tight/ar_single | cap2 | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| private/base/tight/ar_single | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 19.5 | 24 | 24 | 24 | 12 | 18 | 9 | 0 | 0 |
| private/base/tight/ar_single | split | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| private/base/tight/ar_single | split_guard | 3/4 | 3/4 | 0/4 | 0/4 | 18 | 18 | 18 | 18 | 9 | 0 | 9 | 0 | 0 |
| private/base/tight/ar_single | first_only | 3/4 | 4/4 | 2/4 | 2/4 | 16.5 | 19 | 19 | 19 | 9.5 | 5 | 9 | 0 | 0 |
| private/base/tight/ar_single | deadline | 4/4 | 4/4 | 4/4 | 4/4 | 15 | 20 | 20 | 20 | 10 | 10 | 5 | 0 | 0 |
| private/base/tight/trim | fill | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/trim | cap1 | 1/4 | 1/4 | 4/4 | 1/4 | 22.5 | 33 | 33 | 33 | 21.25 | 26 | 5 | 0 | 0 |
| private/base/tight/trim | cap2 | 1/4 | 1/4 | 3/4 | 1/4 | 21 | 29 | 29 | 29 | 18.25 | 22 | 11 | 0 | 0 |
| private/base/tight/trim | cap3 | 2/4 | 2/4 | 3/4 | 2/4 | 24.5 | 30 | 30 | 30 | 21.75 | 19 | 11 | 0 | 0 |
| private/base/tight/trim | split | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/trim | split_guard | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/trim | first_only | 0/4 | 0/4 | 3/4 | 0/4 | 26 | 26 | 26 | 26 | 21.25 | 7 | 19 | 7 | 0 |
| private/base/tight/trim | deadline | 0/4 | 0/4 | 3/4 | 0/4 | 26 | 26 | 26 | 26 | 21.25 | 7 | 19 | 7 | 0 |
| private/base/tight/efficiency | fill | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/efficiency | cap1 | 1/4 | 1/4 | 4/4 | 1/4 | 22.5 | 33 | 33 | 33 | 21.25 | 26 | 5 | 0 | 0 |
| private/base/tight/efficiency | cap2 | 2/4 | 2/4 | 2/4 | 1/4 | 21 | 30 | 30 | 30 | 16.25 | 18 | 7 | 0 | 0 |
| private/base/tight/efficiency | cap3 | 2/4 | 2/4 | 1/4 | 0/4 | 23.75 | 29 | 29 | 29 | 15.5 | 22 | 11 | 0 | 0 |
| private/base/tight/efficiency | split | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/efficiency | split_guard | 3/4 | 3/4 | 4/4 | 3/4 | 20.25 | 24 | 24 | 24 | 19 | 0 | 5 | 0 | 0 |
| private/base/tight/efficiency | first_only | 0/4 | 3/4 | 0/4 | 0/4 | 26.25 | 29 | 29 | 29 | 15.25 | 7 | 11 | 1 | 0 |
| private/base/tight/efficiency | deadline | 0/4 | 3/4 | 0/4 | 0/4 | 26.25 | 29 | 29 | 29 | 15.25 | 7 | 11 | 1 | 0 |
| long/base/long/ar_single | fill | 0/9 | 8/9 | 0/8 | 0/9 | 64.889 | 67 | 67 | 67 | 20.444 | 15 | 33 | 0 | 0 |
| long/base/long/ar_single | cap1 | 2/9 | 2/9 | 8/8 | 2/9 | 42.222 | 72 | 72 | 75 | 36.889 | 63 | 3 | 0 | 0 |
| long/base/long/ar_single | cap2 | 2/9 | 2/9 | 8/8 | 2/9 | 38.222 | 60 | 60 | 63 | 29.333 | 45 | 5 | 0 | 0 |
| long/base/long/ar_single | cap3 | 3/9 | 3/9 | 8/8 | 3/9 | 48.111 | 73 | 73 | 73 | 33.889 | 54 | 9 | 0 | 0 |
| long/base/long/ar_single | cap4 | 5/9 | 5/9 | 8/8 | 5/9 | 40.222 | 54 | 54 | 57 | 24.222 | 35 | 9 | 0 | 0 |
| long/base/long/ar_single | cap5 | 5/9 | 5/9 | 8/8 | 5/9 | 58.889 | 78 | 78 | 78 | 34 | 51 | 17 | 0 | 0 |
| long/base/long/ar_single | cap6 | 6/9 | 6/9 | 8/8 | 6/9 | 54.111 | 70 | 70 | 70 | 29.222 | 51 | 17 | 0 | 0 |
| long/base/long/ar_single | cap7 | 8/9 | 8/9 | 8/8 | 8/9 | 50.667 | 62 | 62 | 62 | 23.556 | 51 | 17 | 0 | 0 |
| long/base/long/ar_single | cap8 | 9/9 | 9/9 | 8/8 | 9/9 | 49.222 | 51 | 51 | 54 | 19 | 32 | 17 | 0 | 0 |
| long/base/long/ar_single | split | 9/9 | 9/9 | 8/8 | 9/9 | 49.222 | 51 | 51 | 54 | 19 | 32 | 17 | 0 | 0 |
| long/base/long/ar_single | split_guard | 9/9 | 9/9 | 8/8 | 9/9 | 49.222 | 51 | 51 | 54 | 19 | 32 | 17 | 0 | 0 |
| long/base/long/ar_single | first_only | 9/9 | 9/9 | 8/8 | 9/9 | 49.222 | 51 | 51 | 54 | 19 | 32 | 17 | 0 | 0 |
| long/base/long/ar_single | deadline | 9/9 | 9/9 | 8/8 | 9/9 | 49.222 | 51 | 51 | 54 | 19 | 32 | 17 | 0 | 0 |
| long/base/long/trim | fill | 1/9 | 9/9 | 0/8 | 1/9 | 68.778 | 73 | 73 | 73 | 20.778 | 0 | 35 | 0 | 0 |
| long/base/long/trim | cap1 | 1/9 | 1/9 | 8/8 | 1/9 | 71.778 | 120 | 120 | 125 | 62.889 | 105 | 5 | 0 | 0 |
| long/base/long/trim | cap2 | 2/9 | 2/9 | 8/8 | 2/9 | 54.444 | 84 | 84 | 89 | 42 | 65 | 7 | 0 | 0 |
| long/base/long/trim | cap3 | 3/9 | 3/9 | 8/8 | 3/9 | 59.667 | 91 | 91 | 91 | 41.889 | 66 | 11 | 0 | 0 |
| long/base/long/trim | cap4 | 4/9 | 4/9 | 8/8 | 4/9 | 49.778 | 66 | 66 | 71 | 30.222 | 47 | 11 | 0 | 0 |
| long/base/long/trim | cap5 | 5/9 | 5/9 | 8/8 | 5/9 | 67.111 | 90 | 90 | 90 | 38.667 | 57 | 19 | 0 | 0 |
| long/base/long/trim | cap6 | 6/9 | 6/9 | 8/8 | 6/9 | 61.667 | 82 | 82 | 82 | 33.222 | 57 | 19 | 0 | 0 |
| long/base/long/trim | cap7 | 7/9 | 7/9 | 8/8 | 7/9 | 57.556 | 74 | 74 | 74 | 26.889 | 57 | 19 | 0 | 0 |
| long/base/long/trim | cap8 | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 0 | 0 |
| long/base/long/trim | split | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 0 | 0 |
| long/base/long/trim | split_guard | 0/9 | 8/9 | 0/8 | 0/9 | 70.889 | 73 | 73 | 73 | 22.889 | 19 | 35 | 0 | 0 |
| long/base/long/trim | first_only | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 1 | 0 |
| long/base/long/trim | deadline | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 1 | 0 |
| long/base/long/efficiency | fill | 1/9 | 9/9 | 0/8 | 1/9 | 68.778 | 73 | 73 | 73 | 20.778 | 0 | 35 | 0 | 0 |
| long/base/long/efficiency | cap1 | 1/9 | 1/9 | 8/8 | 1/9 | 71.778 | 120 | 120 | 125 | 62.889 | 105 | 5 | 0 | 0 |
| long/base/long/efficiency | cap2 | 2/9 | 2/9 | 8/8 | 2/9 | 54.444 | 84 | 84 | 89 | 42 | 65 | 7 | 0 | 0 |
| long/base/long/efficiency | cap3 | 3/9 | 3/9 | 8/8 | 3/9 | 59.667 | 91 | 91 | 91 | 41.889 | 66 | 11 | 0 | 0 |
| long/base/long/efficiency | cap4 | 4/9 | 4/9 | 8/8 | 4/9 | 49.778 | 66 | 66 | 71 | 30.222 | 47 | 11 | 0 | 0 |
| long/base/long/efficiency | cap5 | 5/9 | 5/9 | 8/8 | 5/9 | 67.111 | 90 | 90 | 90 | 38.667 | 57 | 19 | 0 | 0 |
| long/base/long/efficiency | cap6 | 6/9 | 6/9 | 8/8 | 6/9 | 61.667 | 82 | 82 | 82 | 33.222 | 57 | 19 | 0 | 0 |
| long/base/long/efficiency | cap7 | 7/9 | 7/9 | 8/8 | 7/9 | 57.556 | 74 | 74 | 74 | 26.889 | 57 | 19 | 0 | 0 |
| long/base/long/efficiency | cap8 | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 0 | 0 |
| long/base/long/efficiency | split | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 0 | 0 |
| long/base/long/efficiency | split_guard | 0/9 | 8/9 | 0/8 | 0/9 | 70.889 | 73 | 73 | 73 | 22.889 | 19 | 35 | 0 | 0 |
| long/base/long/efficiency | first_only | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 1 | 0 |
| long/base/long/efficiency | deadline | 8/9 | 8/9 | 8/8 | 8/9 | 55.444 | 57 | 57 | 62 | 21.667 | 38 | 19 | 1 | 0 |
| mixed/bins/wide/ar_single | fill | 36/36 | 36/36 | 36/36 | 36/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/wide/ar_single | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/bins/wide/ar_single | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/bins/wide/ar_single | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 191.5 | 311 | 320 | 5355 | 145.25 | 271 | 9 | 0 | 0 |
| mixed/bins/wide/ar_single | split | 36/36 | 36/36 | 36/36 | 36/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/wide/ar_single | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/wide/ar_single | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/wide/ar_single | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/wide/trim | fill | 36/36 | 36/36 | 36/36 | 36/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/wide/trim | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 339.417 | 607 | 633 | 5668 | 319.194 | 585 | 16 | 0 | 0 |
| mixed/bins/wide/trim | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 275.028 | 472 | 485 | 5520 | 243.028 | 429 | 24 | 0 | 0 |
| mixed/bins/wide/trim | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 247.917 | 406 | 429 | 5464 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/bins/wide/trim | split | 36/36 | 36/36 | 36/36 | 36/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/wide/trim | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/wide/trim | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/wide/trim | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/wide/efficiency | fill | 36/36 | 36/36 | 36/36 | 36/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/wide/efficiency | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 336.25 | 601 | 627 | 5662 | 316.361 | 579 | 16 | 0 | 0 |
| mixed/bins/wide/efficiency | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 251.083 | 432 | 455 | 5490 | 215.694 | 397 | 16 | 0 | 0 |
| mixed/bins/wide/efficiency | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 208.306 | 360 | 367 | 5402 | 170.583 | 304 | 24 | 0 | 0 |
| mixed/bins/wide/efficiency | split | 36/36 | 36/36 | 36/36 | 36/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/wide/efficiency | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/wide/efficiency | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/wide/efficiency | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/uniform/ar_single | fill | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/uniform/ar_single | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/bins/uniform/ar_single | cap2 | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/bins/uniform/ar_single | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 191.5 | 311 | 320 | 5355 | 145.25 | 271 | 9 | 0 | 0 |
| mixed/bins/uniform/ar_single | split | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/uniform/ar_single | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/uniform/ar_single | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/uniform/ar_single | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 147.278 | 238 | 241 | 5276 | 106.528 | 217 | 9 | 0 | 0 |
| mixed/bins/uniform/trim | fill | 8/36 | 8/36 | 36/36 | 8/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/uniform/trim | cap1 | 2/36 | 2/36 | 36/36 | 2/36 | 339.417 | 607 | 633 | 5668 | 319.194 | 585 | 16 | 0 | 0 |
| mixed/bins/uniform/trim | cap2 | 4/36 | 4/36 | 36/36 | 4/36 | 275.028 | 472 | 485 | 5520 | 243.028 | 429 | 24 | 0 | 0 |
| mixed/bins/uniform/trim | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 247.917 | 406 | 429 | 5464 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/bins/uniform/trim | split | 8/36 | 8/36 | 36/36 | 8/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/uniform/trim | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/uniform/trim | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/uniform/trim | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/uniform/efficiency | fill | 8/36 | 8/36 | 36/36 | 8/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/uniform/efficiency | cap1 | 2/36 | 2/36 | 36/36 | 2/36 | 336.25 | 601 | 627 | 5662 | 316.361 | 579 | 16 | 0 | 0 |
| mixed/bins/uniform/efficiency | cap2 | 4/36 | 4/36 | 36/36 | 4/36 | 251.083 | 432 | 455 | 5490 | 215.694 | 397 | 16 | 0 | 0 |
| mixed/bins/uniform/efficiency | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 208.306 | 360 | 367 | 5402 | 170.583 | 304 | 24 | 0 | 0 |
| mixed/bins/uniform/efficiency | split | 8/36 | 8/36 | 36/36 | 8/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/uniform/efficiency | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/uniform/efficiency | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 1 | 0 |
| mixed/bins/uniform/efficiency | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 206.194 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 1 | 0 |
| mixed/bins/tiered/ar_single | fill | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/tiered/ar_single | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/bins/tiered/ar_single | cap2 | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/bins/tiered/ar_single | cap3 | 8/36 | 8/36 | 36/36 | 8/36 | 191.5 | 311 | 320 | 5355 | 145.25 | 271 | 9 | 0 | 0 |
| mixed/bins/tiered/ar_single | split | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/tiered/ar_single | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/tiered/ar_single | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 148.139 | 231 | 237 | 5272 | 102.389 | 190 | 9 | 0 | 0 |
| mixed/bins/tiered/ar_single | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 147.389 | 246 | 259 | 5294 | 115.694 | 232 | 9 | 0 | 0 |
| mixed/bins/tiered/trim | fill | 4/36 | 4/36 | 25/36 | 4/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/tiered/trim | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 339.417 | 607 | 633 | 5668 | 319.194 | 585 | 16 | 0 | 0 |
| mixed/bins/tiered/trim | cap2 | 2/36 | 2/36 | 36/36 | 2/36 | 275.028 | 472 | 485 | 5520 | 243.028 | 429 | 24 | 0 | 0 |
| mixed/bins/tiered/trim | cap3 | 2/36 | 2/36 | 36/36 | 2/36 | 247.917 | 406 | 429 | 5464 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/bins/tiered/trim | split | 4/36 | 4/36 | 25/36 | 4/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/tiered/trim | split_guard | 4/36 | 4/36 | 25/36 | 4/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/bins/tiered/trim | first_only | 4/36 | 4/36 | 25/36 | 4/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 4 | 0 |
| mixed/bins/tiered/trim | deadline | 4/36 | 4/36 | 25/36 | 4/36 | 280.194 | 448 | 463 | 5498 | 217.25 | 373 | 40 | 4 | 0 |
| mixed/bins/tiered/efficiency | fill | 4/36 | 4/36 | 36/36 | 4/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/tiered/efficiency | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 336.25 | 601 | 627 | 5662 | 316.361 | 579 | 16 | 0 | 0 |
| mixed/bins/tiered/efficiency | cap2 | 4/36 | 4/36 | 36/36 | 4/36 | 251.083 | 432 | 455 | 5490 | 215.694 | 397 | 16 | 0 | 0 |
| mixed/bins/tiered/efficiency | cap3 | 2/36 | 2/36 | 36/36 | 2/36 | 208.306 | 360 | 367 | 5402 | 170.583 | 304 | 24 | 0 | 0 |
| mixed/bins/tiered/efficiency | split | 4/36 | 4/36 | 36/36 | 4/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/tiered/efficiency | split_guard | 4/36 | 4/36 | 36/36 | 4/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/bins/tiered/efficiency | first_only | 4/36 | 4/36 | 36/36 | 4/36 | 206.25 | 331 | 343 | 5378 | 155.25 | 277 | 24 | 13 | 0 |
| mixed/bins/tiered/efficiency | deadline | 4/36 | 4/36 | 36/36 | 4/36 | 208.472 | 331 | 345 | 5380 | 157.472 | 275 | 24 | 15 | 0 |
| mixed/no4/wide/ar_single | fill | 36/36 | 36/36 | 36/36 | 36/36 | 285.25 | 455 | 461 | 5496 | 201.056 | 390 | 17 | 0 | 0 |
| mixed/no4/wide/ar_single | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/no4/wide/ar_single | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/wide/ar_single | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 367.722 | 607 | 616 | 5651 | 282.139 | 543 | 17 | 0 | 0 |
| mixed/no4/wide/ar_single | split | 36/36 | 36/36 | 36/36 | 36/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/wide/ar_single | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 275.028 | 446 | 447 | 5482 | 192.833 | 372 | 17 | 0 | 0 |
| mixed/no4/wide/ar_single | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/wide/ar_single | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/wide/trim | fill | 36/36 | 36/36 | 36/36 | 36/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/wide/trim | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 475.861 | 852 | 921 | 5956 | 449.194 | 849 | 24 | 0 | 0 |
| mixed/no4/wide/trim | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 289.25 | 504 | 517 | 5552 | 254.583 | 445 | 24 | 0 | 0 |
| mixed/no4/wide/trim | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 248.806 | 406 | 445 | 5480 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/no4/wide/trim | split | 36/36 | 36/36 | 36/36 | 36/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/wide/trim | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/wide/trim | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/wide/trim | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/wide/efficiency | fill | 36/36 | 36/36 | 36/36 | 36/36 | 206.528 | 334 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | cap1 | 36/36 | 36/36 | 36/36 | 36/36 | 376.139 | 663 | 715 | 5750 | 348.083 | 657 | 12 | 0 | 0 |
| mixed/no4/wide/efficiency | cap2 | 36/36 | 36/36 | 36/36 | 36/36 | 277.194 | 473 | 493 | 5528 | 243.917 | 433 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | cap3 | 36/36 | 36/36 | 36/36 | 36/36 | 208.806 | 352 | 371 | 5406 | 171.25 | 304 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | split | 36/36 | 36/36 | 36/36 | 36/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | split_guard | 36/36 | 36/36 | 36/36 | 36/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | first_only | 36/36 | 36/36 | 36/36 | 36/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/wide/efficiency | deadline | 36/36 | 36/36 | 36/36 | 36/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/uniform/ar_single | fill | 8/36 | 8/36 | 36/36 | 8/36 | 285.25 | 455 | 461 | 5496 | 201.056 | 390 | 17 | 0 | 0 |
| mixed/no4/uniform/ar_single | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/no4/uniform/ar_single | cap2 | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/uniform/ar_single | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 367.722 | 607 | 616 | 5651 | 282.139 | 543 | 17 | 0 | 0 |
| mixed/no4/uniform/ar_single | split | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/uniform/ar_single | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 275.028 | 446 | 447 | 5482 | 192.833 | 372 | 17 | 0 | 0 |
| mixed/no4/uniform/ar_single | first_only | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 19 | 0 |
| mixed/no4/uniform/ar_single | deadline | 6/36 | 6/36 | 36/36 | 6/36 | 150.889 | 253 | 268 | 5303 | 125.361 | 241 | 5 | 19 | 0 |
| mixed/no4/uniform/trim | fill | 8/36 | 8/36 | 36/36 | 8/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/uniform/trim | cap1 | 2/36 | 2/36 | 36/36 | 2/36 | 475.861 | 852 | 921 | 5956 | 449.194 | 849 | 24 | 0 | 0 |
| mixed/no4/uniform/trim | cap2 | 4/36 | 4/36 | 36/36 | 4/36 | 289.25 | 504 | 517 | 5552 | 254.583 | 445 | 24 | 0 | 0 |
| mixed/no4/uniform/trim | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 248.806 | 406 | 445 | 5480 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/no4/uniform/trim | split | 8/36 | 8/36 | 36/36 | 8/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/uniform/trim | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/uniform/trim | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 281.972 | 448 | 479 | 5514 | 219.694 | 381 | 40 | 0 | 0 |
| mixed/no4/uniform/trim | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 285.028 | 480 | 517 | 5552 | 241.472 | 445 | 40 | 0 | 0 |
| mixed/no4/uniform/efficiency | fill | 8/36 | 8/36 | 36/36 | 8/36 | 206.528 | 334 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | cap1 | 3/36 | 3/36 | 36/36 | 3/36 | 376.139 | 663 | 715 | 5750 | 348.083 | 657 | 12 | 0 | 0 |
| mixed/no4/uniform/efficiency | cap2 | 4/36 | 4/36 | 36/36 | 4/36 | 277.194 | 473 | 493 | 5528 | 243.917 | 433 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | cap3 | 6/36 | 6/36 | 36/36 | 6/36 | 208.806 | 352 | 371 | 5406 | 171.25 | 304 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | split | 8/36 | 8/36 | 36/36 | 8/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | split_guard | 8/36 | 8/36 | 36/36 | 8/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | first_only | 8/36 | 8/36 | 36/36 | 8/36 | 214.861 | 351 | 361 | 5396 | 165.25 | 283 | 24 | 0 | 0 |
| mixed/no4/uniform/efficiency | deadline | 8/36 | 8/36 | 36/36 | 8/36 | 240.194 | 425 | 445 | 5480 | 200.583 | 385 | 24 | 0 | 0 |
| mixed/no4/tiered/ar_single | fill | 4/36 | 8/36 | 19/36 | 4/36 | 285.25 | 455 | 461 | 5496 | 201.056 | 390 | 17 | 0 | 0 |
| mixed/no4/tiered/ar_single | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 174.25 | 301 | 322 | 5357 | 158.167 | 295 | 3 | 0 | 0 |
| mixed/no4/tiered/ar_single | cap2 | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/tiered/ar_single | cap3 | 2/36 | 6/36 | 19/36 | 2/36 | 367.722 | 607 | 616 | 5651 | 282.139 | 543 | 17 | 0 | 0 |
| mixed/no4/tiered/ar_single | split | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 0 | 0 |
| mixed/no4/tiered/ar_single | split_guard | 4/36 | 6/36 | 19/36 | 4/36 | 275.028 | 446 | 447 | 5482 | 192.833 | 372 | 17 | 0 | 0 |
| mixed/no4/tiered/ar_single | first_only | 6/36 | 6/36 | 36/36 | 6/36 | 151.139 | 251 | 266 | 5301 | 124.722 | 235 | 5 | 9 | 0 |
| mixed/no4/tiered/ar_single | deadline | 6/36 | 6/36 | 36/36 | 6/36 | 150.889 | 253 | 268 | 5303 | 125.361 | 241 | 5 | 9 | 0 |
| mixed/no4/tiered/trim | fill | 4/36 | 4/36 | 25/36 | 4/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/tiered/trim | cap1 | 2/36 | 2/36 | 36/36 | 2/36 | 475.861 | 852 | 921 | 5956 | 449.194 | 849 | 24 | 0 | 0 |
| mixed/no4/tiered/trim | cap2 | 2/36 | 2/36 | 36/36 | 2/36 | 289.25 | 504 | 517 | 5552 | 254.583 | 445 | 24 | 0 | 0 |
| mixed/no4/tiered/trim | cap3 | 2/36 | 2/36 | 36/36 | 2/36 | 248.806 | 406 | 445 | 5480 | 210.139 | 357 | 40 | 0 | 0 |
| mixed/no4/tiered/trim | split | 4/36 | 4/36 | 25/36 | 4/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/tiered/trim | split_guard | 4/36 | 4/36 | 25/36 | 4/36 | 280.417 | 448 | 471 | 5506 | 217.25 | 373 | 40 | 0 | 0 |
| mixed/no4/tiered/trim | first_only | 2/36 | 2/36 | 26/36 | 2/36 | 281.083 | 448 | 479 | 5514 | 219.25 | 381 | 40 | 8 | 0 |
| mixed/no4/tiered/trim | deadline | 2/36 | 2/36 | 34/36 | 2/36 | 280.583 | 480 | 517 | 5552 | 236.806 | 445 | 40 | 8 | 0 |
| mixed/no4/tiered/efficiency | fill | 4/36 | 4/36 | 36/36 | 4/36 | 206.528 | 334 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/tiered/efficiency | cap1 | 4/36 | 4/36 | 36/36 | 4/36 | 376.139 | 663 | 715 | 5750 | 348.083 | 657 | 12 | 0 | 0 |
| mixed/no4/tiered/efficiency | cap2 | 2/36 | 2/36 | 36/36 | 2/36 | 277.194 | 473 | 493 | 5528 | 243.917 | 433 | 24 | 0 | 0 |
| mixed/no4/tiered/efficiency | cap3 | 2/36 | 2/36 | 36/36 | 2/36 | 208.806 | 352 | 371 | 5406 | 171.25 | 304 | 24 | 0 | 0 |
| mixed/no4/tiered/efficiency | split | 4/36 | 4/36 | 36/36 | 4/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/tiered/efficiency | split_guard | 4/36 | 4/36 | 36/36 | 4/36 | 206.583 | 336 | 349 | 5384 | 155.25 | 277 | 24 | 0 | 0 |
| mixed/no4/tiered/efficiency | first_only | 4/36 | 4/36 | 36/36 | 4/36 | 213.917 | 348 | 349 | 5384 | 164.583 | 283 | 24 | 2 | 0 |
| mixed/no4/tiered/efficiency | deadline | 4/36 | 4/36 | 36/36 | 4/36 | 241.528 | 424 | 457 | 5492 | 203.25 | 397 | 24 | 2 | 0 |
| cost/bins/wide/ar_single | fill | 3/3 | 3/3 | — | 3/3 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| cost/bins/wide/ar_single | cap1 | 3/3 | 3/3 | — | 3/3 | 6 | 9 | 9 | 9 | 6 | 6 | — | 0 | 0 |
| cost/bins/wide/ar_single | cap2 | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/bins/wide/ar_single | cap3 | 3/3 | 3/3 | — | 3/3 | 9 | 9 | 9 | 9 | 9 | 0 | — | 0 | 0 |
| cost/bins/wide/ar_single | split | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/bins/wide/ar_single | split_guard | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/bins/wide/ar_single | first_only | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/bins/wide/ar_single | deadline | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/bins/wide/trim | fill | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/trim | cap1 | 3/3 | 3/3 | — | 3/3 | 20 | 30 | 30 | 30 | 20 | 20 | — | 0 | 0 |
| cost/bins/wide/trim | cap2 | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/bins/wide/trim | cap3 | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/trim | split | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/trim | split_guard | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/trim | first_only | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/trim | deadline | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | fill | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | cap1 | 3/3 | 3/3 | — | 3/3 | 20 | 30 | 30 | 30 | 20 | 20 | — | 0 | 0 |
| cost/bins/wide/efficiency | cap2 | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/bins/wide/efficiency | cap3 | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | split | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | split_guard | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | first_only | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/bins/wide/efficiency | deadline | 3/3 | 3/3 | — | 3/3 | 16 | 16 | 16 | 16 | 16 | 0 | — | 0 | 0 |
| cost/no4/wide/ar_single | fill | 3/3 | 3/3 | — | 3/3 | 17 | 17 | 17 | 17 | 17 | 0 | — | 0 | 0 |
| cost/no4/wide/ar_single | cap1 | 3/3 | 3/3 | — | 3/3 | 6 | 9 | 9 | 9 | 6 | 6 | — | 0 | 0 |
| cost/no4/wide/ar_single | cap2 | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/no4/wide/ar_single | cap3 | 3/3 | 3/3 | — | 3/3 | 17 | 17 | 17 | 17 | 17 | 0 | — | 0 | 0 |
| cost/no4/wide/ar_single | split | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/no4/wide/ar_single | split_guard | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/no4/wide/ar_single | first_only | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/no4/wide/ar_single | deadline | 3/3 | 3/3 | — | 3/3 | 6 | 8 | 8 | 8 | 6 | 5 | — | 0 | 0 |
| cost/no4/wide/trim | fill | 3/3 | 3/3 | — | 3/3 | 24 | 24 | 24 | 24 | 24 | 0 | — | 0 | 0 |
| cost/no4/wide/trim | cap1 | 3/3 | 3/3 | — | 3/3 | 20 | 30 | 30 | 30 | 20 | 20 | — | 0 | 0 |
| cost/no4/wide/trim | cap2 | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/trim | cap3 | 3/3 | 3/3 | — | 3/3 | 24 | 24 | 24 | 24 | 24 | 0 | — | 0 | 0 |
| cost/no4/wide/trim | split | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/trim | split_guard | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/trim | first_only | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/trim | deadline | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/efficiency | fill | 3/3 | 3/3 | — | 3/3 | 24 | 24 | 24 | 24 | 24 | 0 | — | 0 | 0 |
| cost/no4/wide/efficiency | cap1 | 3/3 | 3/3 | — | 3/3 | 20 | 30 | 30 | 30 | 20 | 20 | — | 0 | 0 |
| cost/no4/wide/efficiency | cap2 | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/efficiency | cap3 | 3/3 | 3/3 | — | 3/3 | 24 | 24 | 24 | 24 | 24 | 0 | — | 0 | 0 |
| cost/no4/wide/efficiency | split | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/efficiency | split_guard | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/efficiency | first_only | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |
| cost/no4/wide/efficiency | deadline | 3/3 | 3/3 | — | 3/3 | 15.333 | 22 | 22 | 22 | 15.333 | 12 | — | 0 | 0 |

## 每个有效配对与受损者

comparisons 和 impacts，每行一个有效流配对。时延差均为待测减参照。优、快标记事后达标最多、排空最短的固定参照。恶化列为人数/最大增加/并列 ID，0 为无人变慢。末列为等待下降但 TTFT 增加。双方违约与双方达标全名单见 comparisons 的 both_failed、both_ok。

| 条件 | 待测 | 参照 | Δ达标 | 救回 | 新违约 | Δ均响 | ΔP95 | Δ最大响应 | Δ排空 | 等待恶化 | TTFT恶化 | 响应恶化 | 反向变化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four/base/equal/ar_single | deadline | cap1优 | 0 | — | — | 1.5 | -3 | -3 | -3 | 0 | 2/6/A | 2/6/A | B |
| four/base/equal/ar_single | deadline | cap2优 | 0 | — | — | 1.5 | -1 | -1 | -1 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/equal/ar_single | deadline | cap3优 | 0 | — | — | -0.75 | -3 | -3 | -3 | 0 | 0 | 0 | — |
| four/base/equal/ar_single | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/equal/trim | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/equal/trim | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/equal/trim | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/trim | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/trim | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/equal/trim | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/equal/trim | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/equal/trim | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/trim | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/trim | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/trim | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/efficiency | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/equal/efficiency | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/equal/efficiency | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/equal/efficiency | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/efficiency | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/equal/efficiency | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/equal/efficiency | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/equal/efficiency | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/efficiency | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/efficiency | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/equal/efficiency | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/ar_single | deadline | cap1优 | 0 | — | — | 0 | -2 | -2 | -2 | 0 | 2/2/A | 2/2/A | C |
| four/base/tight/ar_single | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/ar_single | deadline | cap3 | 1 | A | — | -2.25 | -2 | -2 | -2 | 1/5/C | 1/1/C | 1/1/C | — |
| four/base/tight/ar_single | deadline | fill快 | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| four/base/tight/ar_single | deadline | split | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| four/base/tight/ar_single | deadline | split_guard | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| four/base/tight/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/trim | deadline | cap1优 | 0 | — | — | 0.75 | -4 | -4 | -4 | 0 | 2/6/B | 2/6/B | C |
| four/base/tight/trim | deadline | cap2 | 1 | A | — | 2.75 | 2 | 2 | 2 | 1/5/B | 3/9/B | 3/9/B | C,D |
| four/base/tight/trim | deadline | cap3 | 1 | A | — | 1 | 0 | 0 | 0 | 2/5/B,C | 2/5/B,C | 2/5/B,C | — |
| four/base/tight/trim | deadline | fill快 | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/trim | deadline | split | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/trim | deadline | split_guard | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/trim | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/trim | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/tight/trim | cap2 | AR/cap2 | -1 | — | A | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/tight/trim | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/tight/trim | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/trim | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/trim | first_only | AR/first_only | 0 | — | — | 5.75 | 6 | 6 | 6 | 1/5/B | 3/11/B | 3/11/B | — |
| four/base/tight/trim | deadline | AR/deadline | 0 | — | — | 5.75 | 6 | 6 | 6 | 1/5/B | 3/11/B | 3/11/B | — |
| four/base/tight/efficiency | deadline | cap1优 | 0 | — | — | 0.75 | -4 | -4 | -4 | 0 | 2/6/B | 2/6/B | C |
| four/base/tight/efficiency | deadline | cap2 | 1 | A | — | 2.75 | 2 | 2 | 2 | 1/5/B | 3/9/B | 3/9/B | C,D |
| four/base/tight/efficiency | deadline | cap3 | 1 | A | — | 1 | 0 | 0 | 0 | 2/5/B,C | 2/5/B,C | 2/5/B,C | — |
| four/base/tight/efficiency | deadline | fill快 | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/efficiency | deadline | split | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/efficiency | deadline | split_guard | 1 | A | — | 2.25 | 5 | 5 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| four/base/tight/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tight/efficiency | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/efficiency | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/tight/efficiency | cap2 | AR/cap2 | -1 | — | A | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/tight/efficiency | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/tight/efficiency | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/efficiency | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tight/efficiency | first_only | AR/first_only | 0 | — | — | 5.75 | 6 | 6 | 6 | 1/5/B | 3/11/B | 3/11/B | — |
| four/base/tight/efficiency | deadline | AR/deadline | 0 | — | — | 5.75 | 6 | 6 | 6 | 1/5/B | 3/11/B | 3/11/B | — |
| four/base/tail/ar_single | deadline | cap1优 | 0 | — | — | 1.5 | -3 | -3 | -3 | 0 | 2/6/A | 2/6/A | B |
| four/base/tail/ar_single | deadline | cap2优 | 0 | — | — | 1.5 | -1 | -1 | -1 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/tail/ar_single | deadline | cap3优 | 0 | — | — | -0.75 | -3 | -3 | -3 | 0 | 0 | 0 | — |
| four/base/tail/ar_single | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/tail/trim | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/tail/trim | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/tail/trim | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/trim | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/trim | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/tail/trim | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/tail/trim | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/tail/trim | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/trim | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/trim | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/trim | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/efficiency | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/tail/efficiency | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/tail/efficiency | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/tail/efficiency | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/efficiency | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/tail/efficiency | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/tail/efficiency | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/tail/efficiency | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/efficiency | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/efficiency | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/tail/efficiency | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/ar_single | deadline | cap1优 | 0 | — | — | 1.5 | -3 | -3 | -3 | 0 | 2/6/A | 2/6/A | B |
| four/base/wide/ar_single | deadline | cap2优 | 0 | — | — | 1.5 | -1 | -1 | -1 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/wide/ar_single | deadline | cap3优 | 0 | — | — | -0.75 | -3 | -3 | -3 | 0 | 0 | 0 | — |
| four/base/wide/ar_single | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/wide/trim | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/wide/trim | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/wide/trim | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/trim | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/trim | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/wide/trim | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/wide/trim | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/wide/trim | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/trim | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/trim | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/trim | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/efficiency | deadline | cap1优 | 0 | — | — | -1.5 | -9 | -9 | -9 | 0 | 2/6/A | 2/6/A | B |
| four/base/wide/efficiency | deadline | cap2优 | 0 | — | — | 0.5 | -3 | -3 | -3 | 0 | 2/4/A,B | 2/4/A,B | — |
| four/base/wide/efficiency | deadline | cap3优 | 0 | — | — | -1.25 | -5 | -5 | -5 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| four/base/wide/efficiency | fill | AR/fill | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/efficiency | cap1 | AR/cap1 | 0 | — | — | 5 | 8 | 8 | 8 | 3/6/D | 4/8/D | 4/8/D | — |
| four/base/wide/efficiency | cap2 | AR/cap2 | 0 | — | — | 3 | 4 | 4 | 4 | 2/2/C,D | 4/4/C,D | 4/4/C,D | — |
| four/base/wide/efficiency | cap3 | AR/cap3 | 0 | — | — | 2.5 | 4 | 4 | 4 | 1/2/D | 4/4/D | 4/4/D | — |
| four/base/wide/efficiency | split | AR/split | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/efficiency | split_guard | AR/split_guard | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/efficiency | first_only | AR/first_only | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| four/base/wide/efficiency | deadline | AR/deadline | 0 | — | — | 2 | 2 | 2 | 2 | 0 | 4/2/A,B,C,D | 4/2/A,B,C,D | — |
| resident/base/relaxed/ar_single | deadline | cap1优 | 0 | — | — | 0 | -1 | -1 | -1 | 0 | 1/2/B | 1/2/B | — |
| resident/base/relaxed/ar_single | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/ar_single | deadline | cap3优 | 0 | — | — | -2.25 | -1 | -1 | -1 | 1/5/D | 0 | 0 | — |
| resident/base/relaxed/ar_single | deadline | fill优 | 0 | — | — | -2.25 | -1 | -1 | -1 | 1/5/D | 0 | 0 | — |
| resident/base/relaxed/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | deadline | cap1优 | 0 | — | — | -1.5 | -4 | -4 | -9 | 0 | 1/1/B | 2/6/A | B |
| resident/base/relaxed/trim | deadline | cap2优 | 0 | — | — | 0.5 | 2 | 2 | -3 | 0 | 1/4/B | 2/4/A,B | — |
| resident/base/relaxed/trim | deadline | cap3优 | 0 | — | — | -1.25 | 0 | 0 | -5 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/trim | fill | AR/fill | 0 | — | — | 3.25 | 6 | 6 | 1 | 0 | 4/2/A | 4/10/A | B,C,D |
| resident/base/relaxed/trim | cap1 | AR/cap1 | 0 | — | — | 7 | 10 | 10 | 10 | 3/8/D | 4/10/D | 4/10/D | — |
| resident/base/relaxed/trim | cap2 | AR/cap2 | 0 | — | — | 5 | 5 | 5 | 5 | 2/6/C | 4/8/C | 4/8/C | B |
| resident/base/relaxed/trim | cap3 | AR/cap3 | 0 | — | — | 4.5 | 6 | 6 | 6 | 1/10/D | 4/6/D | 4/10/A | B,C |
| resident/base/relaxed/trim | split | AR/split | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/trim | split_guard | AR/split_guard | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/trim | first_only | AR/first_only | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/trim | deadline | AR/deadline | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/efficiency | deadline | cap1优 | 0 | — | — | -1.5 | -4 | -4 | -9 | 0 | 1/1/B | 2/6/A | B |
| resident/base/relaxed/efficiency | deadline | cap2优 | 0 | — | — | 0.5 | 2 | 2 | -3 | 0 | 1/4/B | 2/4/A,B | — |
| resident/base/relaxed/efficiency | deadline | cap3优 | 0 | — | — | -1.25 | 0 | 0 | -5 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/relaxed/efficiency | fill | AR/fill | 0 | — | — | 3.25 | 6 | 6 | 1 | 0 | 4/2/A | 4/10/A | B,C,D |
| resident/base/relaxed/efficiency | cap1 | AR/cap1 | 0 | — | — | 7 | 10 | 10 | 10 | 3/8/D | 4/10/D | 4/10/D | — |
| resident/base/relaxed/efficiency | cap2 | AR/cap2 | 0 | — | — | 5 | 5 | 5 | 5 | 2/6/C | 4/8/C | 4/8/C | B |
| resident/base/relaxed/efficiency | cap3 | AR/cap3 | 0 | — | — | 4.5 | 6 | 6 | 6 | 1/10/D | 4/6/D | 4/10/A | B,C |
| resident/base/relaxed/efficiency | split | AR/split | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/efficiency | split_guard | AR/split_guard | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/efficiency | first_only | AR/first_only | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/relaxed/efficiency | deadline | AR/deadline | 0 | — | — | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/ar_single | deadline | cap1优 | 0 | — | — | 0 | -1 | -1 | -1 | 0 | 1/2/B | 1/2/B | — |
| resident/base/strict/ar_single | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/ar_single | deadline | cap3优 | 0 | — | — | -2.25 | -1 | -1 | -1 | 1/5/D | 0 | 0 | — |
| resident/base/strict/ar_single | deadline | fill优 | 0 | — | — | -2.25 | -1 | -1 | -1 | 1/5/D | 0 | 0 | — |
| resident/base/strict/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/trim | deadline | cap1优 | 0 | — | — | 0.75 | -4 | -4 | -4 | 0 | 2/6/B | 2/6/B | C |
| resident/base/strict/trim | deadline | cap2 | 1 | A | — | 2.75 | 2 | 2 | 2 | 1/5/B | 3/9/B | 3/9/B | C,D |
| resident/base/strict/trim | deadline | cap3 | 1 | A | — | 1 | 0 | 0 | 0 | 2/5/B,C | 2/5/B,C | 2/5/B,C | — |
| resident/base/strict/trim | deadline | fill快 | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/trim | deadline | split | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/trim | deadline | split_guard | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/trim | deadline | first_only | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/trim | fill | AR/fill | -1 | — | A | 3.25 | 6 | 6 | 1 | 0 | 4/2/A | 4/10/A | B,C,D |
| resident/base/strict/trim | cap1 | AR/cap1 | 0 | — | — | 7 | 10 | 10 | 10 | 3/8/D | 4/10/D | 4/10/D | — |
| resident/base/strict/trim | cap2 | AR/cap2 | -1 | — | A | 5 | 5 | 5 | 5 | 2/6/C | 4/8/C | 4/8/C | B |
| resident/base/strict/trim | cap3 | AR/cap3 | -1 | — | A | 4.5 | 6 | 6 | 6 | 1/10/D | 4/6/D | 4/10/A | B,C |
| resident/base/strict/trim | split | AR/split | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/trim | split_guard | AR/split_guard | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/trim | first_only | AR/first_only | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/trim | deadline | AR/deadline | 0 | — | — | 7.75 | 7 | 7 | 7 | 2/4/B,C | 4/10/B,C | 4/10/B,C | D |
| resident/base/strict/efficiency | deadline | cap1优 | 0 | — | — | 0.75 | -4 | -4 | -4 | 0 | 2/6/B | 2/6/B | C |
| resident/base/strict/efficiency | deadline | cap2 | 1 | A | — | 2.75 | 2 | 2 | 2 | 1/5/B | 3/9/B | 3/9/B | C,D |
| resident/base/strict/efficiency | deadline | cap3 | 1 | A | — | 1 | 0 | 0 | 0 | 2/5/B,C | 2/5/B,C | 2/5/B,C | — |
| resident/base/strict/efficiency | deadline | fill快 | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/efficiency | deadline | split | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/efficiency | deadline | split_guard | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/efficiency | deadline | first_only | 1 | A | — | 2.25 | 0 | 0 | 5 | 3/5/B,C,D | 3/5/B,C,D | 3/5/B,C,D | — |
| resident/base/strict/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| resident/base/strict/efficiency | fill | AR/fill | -1 | — | A | 3.25 | 6 | 6 | 1 | 0 | 4/2/A | 4/10/A | B,C,D |
| resident/base/strict/efficiency | cap1 | AR/cap1 | 0 | — | — | 7 | 10 | 10 | 10 | 3/8/D | 4/10/D | 4/10/D | — |
| resident/base/strict/efficiency | cap2 | AR/cap2 | -1 | — | A | 5 | 5 | 5 | 5 | 2/6/C | 4/8/C | 4/8/C | B |
| resident/base/strict/efficiency | cap3 | AR/cap3 | -1 | — | A | 4.5 | 6 | 6 | 6 | 1/10/D | 4/6/D | 4/10/A | B,C |
| resident/base/strict/efficiency | split | AR/split | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/efficiency | split_guard | AR/split_guard | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/efficiency | first_only | AR/first_only | -1 | — | A | 5.5 | 7 | 7 | 2 | 0 | 4/5/B,C | 4/10/A | B,C,D |
| resident/base/strict/efficiency | deadline | AR/deadline | 0 | — | — | 7.75 | 7 | 7 | 7 | 2/4/B,C | 4/10/B,C | 4/10/B,C | D |
| multiple/base/strict/ar_single | deadline | cap1优 | 0 | — | — | 1.5 | 2 | 2 | -3 | 0 | 1/3/B | 2/6/A | B |
| multiple/base/strict/ar_single | deadline | cap2优 | 0 | — | — | 1.5 | 4 | 4 | -1 | 0 | 1/4/B | 2/4/A,B | — |
| multiple/base/strict/ar_single | deadline | cap3优 | 0 | — | — | -0.75 | 0 | 0 | -3 | 0 | 0 | 0 | — |
| multiple/base/strict/ar_single | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/trim | deadline | cap1 | 1 | D | — | -2 | -6 | -6 | -6 | 0 | 0 | 1/2/A | — |
| multiple/base/strict/trim | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/trim | deadline | cap3优 | 0 | — | — | -1.75 | -2 | -2 | -2 | 1/7/C | 1/3/C | 1/3/C | — |
| multiple/base/strict/trim | deadline | fill优快 | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/trim | deadline | split | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/trim | deadline | split_guard | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/trim | deadline | first_only | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/trim | fill | AR/fill | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/trim | cap1 | AR/cap1 | -2 | — | A,D | 6 | 9 | 9 | 9 | 3/7/D | 4/9/D | 4/9/D | — |
| multiple/base/strict/trim | cap2 | AR/cap2 | -1 | — | A | 4 | 5 | 5 | 5 | 3/3/C,D | 4/5/C,D | 4/5/C,D | — |
| multiple/base/strict/trim | cap3 | AR/cap3 | -1 | — | A | 3.5 | 3 | 3 | 5 | 3/3/D | 4/5/D | 4/5/D | — |
| multiple/base/strict/trim | split | AR/split | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/trim | split_guard | AR/split_guard | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/trim | first_only | AR/first_only | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/trim | deadline | AR/deadline | -1 | — | A | 2.5 | 1 | 1 | 6 | 3/8/C,D | 3/6/C,D | 2/6/C,D | — |
| multiple/base/strict/efficiency | deadline | cap1 | 1 | D | — | -2 | -6 | -6 | -6 | 0 | 0 | 1/2/A | — |
| multiple/base/strict/efficiency | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/efficiency | deadline | cap3优 | 0 | — | — | -1.75 | -2 | -2 | -2 | 1/7/C | 1/3/C | 1/3/C | — |
| multiple/base/strict/efficiency | deadline | fill优快 | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/efficiency | deadline | split | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/efficiency | deadline | split_guard | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/efficiency | deadline | first_only | 0 | — | — | -0.5 | -2 | -2 | 3 | 2/7/C,D | 2/3/C,D | 2/3/C,D | — |
| multiple/base/strict/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| multiple/base/strict/efficiency | fill | AR/fill | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/efficiency | cap1 | AR/cap1 | -2 | — | A,D | 6 | 9 | 9 | 9 | 3/7/D | 4/9/D | 4/9/D | — |
| multiple/base/strict/efficiency | cap2 | AR/cap2 | -1 | — | A | 4 | 5 | 5 | 5 | 3/3/C,D | 4/5/C,D | 4/5/C,D | — |
| multiple/base/strict/efficiency | cap3 | AR/cap3 | -1 | — | A | 3.5 | 3 | 3 | 5 | 3/3/D | 4/5/D | 4/5/D | — |
| multiple/base/strict/efficiency | split | AR/split | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/efficiency | split_guard | AR/split_guard | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/efficiency | first_only | AR/first_only | -1 | — | A | 3 | 3 | 3 | 3 | 3/1/B,C,D | 4/4/A | 4/3/A,B,C,D | — |
| multiple/base/strict/efficiency | deadline | AR/deadline | -1 | — | A | 2.5 | 1 | 1 | 6 | 3/8/C,D | 3/6/C,D | 2/6/C,D | — |
| tree/base/tight/ar_single | deadline | cap1 | 1 | D | — | 0 | -4 | -4 | -4 | 0 | 1/2/A | 2/4/A | — |
| tree/base/tight/ar_single | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/ar_single | deadline | cap3 | 2 | A,D | — | -4.5 | -4 | -4 | -4 | 1/10/C | 1/6/C | 1/2/C | — |
| tree/base/tight/ar_single | deadline | fill快 | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| tree/base/tight/ar_single | deadline | split | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| tree/base/tight/ar_single | deadline | split_guard | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| tree/base/tight/ar_single | deadline | first_only | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| tree/base/tight/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/trim | deadline | cap1 | -1 | — | B | 3.75 | -2 | -2 | -2 | 0 | 2/12/B | 2/12/B | C |
| tree/base/tight/trim | deadline | cap2 | -1 | — | B | 4.75 | 4 | 4 | 4 | 1/7/B | 3/15/B | 3/15/B | C,D |
| tree/base/tight/trim | deadline | cap3 | -2 | — | B,C | 0.5 | 0 | 0 | 0 | 2/7/B,C | 2/7/B,C | 2/7/B,C | — |
| tree/base/tight/trim | deadline | fill优快 | -3 | — | B,C,D | 2.25 | 7 | 7 | 7 | 3/7/B,C,D | 3/7/B,C,D | 3/7/B,C,D | — |
| tree/base/tight/trim | deadline | split | -3 | — | B,C,D | 2.25 | 7 | 7 | 7 | 3/7/B,C,D | 3/7/B,C,D | 3/7/B,C,D | — |
| tree/base/tight/trim | deadline | split_guard | -3 | — | B,C,D | 2.25 | 7 | 7 | 7 | 3/7/B,C,D | 3/7/B,C,D | 3/7/B,C,D | — |
| tree/base/tight/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/trim | fill | AR/fill | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/trim | cap1 | AR/cap1 | -2 | — | A,C | 2.5 | 4 | 4 | 4 | 3/3/D | 4/7/D | 4/4/D | — |
| tree/base/tight/trim | cap2 | AR/cap2 | -3 | — | A,C,D | 1.5 | 2 | 2 | 2 | 2/1/C,D | 4/7/C,D | 4/2/C,D | — |
| tree/base/tight/trim | cap3 | AR/cap3 | 0 | — | — | 1.25 | 2 | 2 | 2 | 1/1/D | 4/10/A,B,C | 4/2/D | — |
| tree/base/tight/trim | split | AR/split | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/trim | split_guard | AR/split_guard | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/trim | first_only | AR/first_only | -3 | — | B,C,D | 4.75 | 7 | 7 | 7 | 3/7/B | 4/21/B | 3/12/B | — |
| tree/base/tight/trim | deadline | AR/deadline | -4 | — | A,B,C,D | 6.25 | 6 | 6 | 6 | 1/7/B | 4/21/B | 3/16/B | C,D |
| tree/base/tight/efficiency | deadline | cap1 | 2 | C,D | — | 1.25 | -3 | -3 | -3 | 0 | 1/4/B | 2/4/B,C | — |
| tree/base/tight/efficiency | deadline | cap2 | 2 | C,D | — | 2.25 | 3 | 3 | 3 | 1/7/B | 1/7/B | 3/7/B | — |
| tree/base/tight/efficiency | deadline | cap3 | 1 | D | — | -0.5 | 3 | 3 | 3 | 2/7/B,C | 2/7/B,C | 2/3/C,D | — |
| tree/base/tight/efficiency | deadline | fill优快 | 0 | — | — | -0.25 | 6 | 6 | 6 | 3/7/B,C,D | 0 | 2/6/C,D | — |
| tree/base/tight/efficiency | deadline | split | 0 | — | — | -0.25 | 6 | 6 | 6 | 3/7/B,C,D | 0 | 2/6/C,D | — |
| tree/base/tight/efficiency | deadline | split_guard | 0 | — | — | -0.25 | 6 | 6 | 6 | 3/7/B,C,D | 0 | 2/6/C,D | — |
| tree/base/tight/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| tree/base/tight/efficiency | fill | AR/fill | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/efficiency | cap1 | AR/cap1 | -2 | — | A,C | 2.5 | 4 | 4 | 4 | 3/3/D | 4/7/D | 4/4/D | — |
| tree/base/tight/efficiency | cap2 | AR/cap2 | -3 | — | A,C,D | 1.5 | 2 | 2 | 2 | 2/1/C,D | 4/7/C,D | 4/2/C,D | — |
| tree/base/tight/efficiency | cap3 | AR/cap3 | 0 | — | — | -0.25 | -2 | -2 | -2 | 0 | 4/2/A,B,C | 2/4/B,C | D |
| tree/base/tight/efficiency | split | AR/split | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/efficiency | split_guard | AR/split_guard | 0 | — | — | 1 | 1 | 1 | 1 | 0 | 4/10/A,B,C,D | 4/1/A,B,C,D | — |
| tree/base/tight/efficiency | first_only | AR/first_only | 0 | — | — | 2.25 | 6 | 6 | 6 | 3/7/B | 4/13/B | 3/6/C,D | — |
| tree/base/tight/efficiency | deadline | AR/deadline | -1 | — | A | 3.75 | 5 | 5 | 5 | 1/7/B | 4/13/B | 3/8/B | C,D |
| empty/base/tight/ar_single | deadline | cap1 | 1 | D | — | 0 | -4 | -4 | -4 | 0 | 1/2/A | 2/4/A | — |
| empty/base/tight/ar_single | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| empty/base/tight/ar_single | deadline | cap3 | 2 | A,D | — | -4.5 | -4 | -4 | -4 | 1/10/C | 1/6/C | 1/2/C | — |
| empty/base/tight/ar_single | deadline | fill快 | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| empty/base/tight/ar_single | deadline | split | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| empty/base/tight/ar_single | deadline | split_guard | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| empty/base/tight/ar_single | deadline | first_only | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| empty/base/tight/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| empty/base/tight/trim | deadline | cap1 | 0 | C | A | -2.75 | -6 | -6 | -6 | 0 | 0 | 1/2/A | — |
| empty/base/tight/trim | deadline | cap2 | 1 | C | — | 1.25 | 6 | 6 | 6 | 2/10/D | 2/8/D | 2/6/D | — |
| empty/base/tight/trim | deadline | cap3 | 0 | — | — | -2.25 | 2 | 2 | 2 | 3/12/C | 3/8/C | 2/2/C,D | — |
| empty/base/tight/trim | deadline | fill优快 | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/trim | deadline | split | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/trim | deadline | split_guard | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/trim | deadline | first_only | 2 | B,C | — | -2 | 7 | 7 | 7 | 2/19/D | 2/13/D | 1/7/D | — |
| empty/base/tight/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| empty/base/tight/trim | fill | AR/fill | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/trim | cap1 | AR/cap1 | -1 | — | C | 10 | 16 | 16 | 16 | 3/12/D | 4/14/D | 4/16/D | — |
| empty/base/tight/trim | cap2 | AR/cap2 | -3 | — | A,C,D | 6 | 8 | 8 | 8 | 2/4/C,D | 4/6/C,D | 4/8/C,D | — |
| empty/base/tight/trim | cap3 | AR/cap3 | 0 | — | — | 5 | 8 | 8 | 8 | 1/4/D | 4/6/D | 4/8/D | — |
| empty/base/tight/trim | split | AR/split | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/trim | split_guard | AR/split_guard | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/trim | first_only | AR/first_only | -3 | — | B,C,D | 7.75 | 8 | 8 | 8 | 1/5/B | 3/11/B | 4/13/B | — |
| empty/base/tight/trim | deadline | AR/deadline | -2 | — | A,D | 7.25 | 14 | 14 | 14 | 3/14/D | 3/14/D | 4/14/D | — |
| empty/base/tight/efficiency | deadline | cap1 | 0 | C | A | -2.75 | -6 | -6 | -6 | 0 | 0 | 1/2/A | — |
| empty/base/tight/efficiency | deadline | cap2 | 1 | C | — | 1.25 | 6 | 6 | 6 | 2/10/D | 2/8/D | 2/6/D | — |
| empty/base/tight/efficiency | deadline | cap3 | 0 | — | — | -2.25 | 2 | 2 | 2 | 3/12/C | 3/8/C | 2/2/C,D | — |
| empty/base/tight/efficiency | deadline | fill优快 | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/efficiency | deadline | split | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/efficiency | deadline | split_guard | -1 | — | D | 0.25 | 12 | 12 | 12 | 3/24/D | 3/18/D | 2/12/D | — |
| empty/base/tight/efficiency | deadline | first_only | 2 | B,C | — | -2 | 7 | 7 | 7 | 2/19/D | 2/13/D | 1/7/D | — |
| empty/base/tight/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| empty/base/tight/efficiency | fill | AR/fill | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/efficiency | cap1 | AR/cap1 | -1 | — | C | 10 | 16 | 16 | 16 | 3/12/D | 4/14/D | 4/16/D | — |
| empty/base/tight/efficiency | cap2 | AR/cap2 | -3 | — | A,C,D | 6 | 8 | 8 | 8 | 2/4/C,D | 4/6/C,D | 4/8/C,D | — |
| empty/base/tight/efficiency | cap3 | AR/cap3 | 0 | — | — | 5 | 8 | 8 | 8 | 1/4/D | 4/6/D | 4/8/D | — |
| empty/base/tight/efficiency | split | AR/split | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/efficiency | split_guard | AR/split_guard | 0 | — | — | 4 | 4 | 4 | 4 | 0 | 4/2/A,B,C,D | 4/4/A,B,C,D | — |
| empty/base/tight/efficiency | first_only | AR/first_only | -3 | — | B,C,D | 7.75 | 8 | 8 | 8 | 1/5/B | 3/11/B | 4/13/B | — |
| empty/base/tight/efficiency | deadline | AR/deadline | -2 | — | A,D | 7.25 | 14 | 14 | 14 | 3/14/D | 3/14/D | 4/14/D | — |
| private/base/tight/ar_single | deadline | cap1 | 1 | D | — | 0 | -4 | -4 | -4 | 0 | 1/2/A | 2/4/A | — |
| private/base/tight/ar_single | deadline | cap2优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/ar_single | deadline | cap3 | 2 | A,D | — | -4.5 | -4 | -4 | -4 | 1/10/C | 1/6/C | 1/2/C | — |
| private/base/tight/ar_single | deadline | fill快 | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| private/base/tight/ar_single | deadline | split | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| private/base/tight/ar_single | deadline | split_guard | 1 | A | — | -3 | 2 | 2 | 2 | 2/10/C,D | 2/6/C,D | 2/2/C,D | — |
| private/base/tight/ar_single | deadline | first_only | 1 | A | — | -1.5 | 1 | 1 | 1 | 2/5/C,D | 2/1/C,D | 2/1/C,D | — |
| private/base/tight/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/trim | deadline | cap1 | -1 | — | B | 3.5 | -7 | -7 | -7 | 0 | 1/7/B | 2/14/A | B |
| private/base/tight/trim | deadline | cap2 | -1 | — | B | 5 | -3 | -3 | -3 | 1/7/B | 2/15/B | 3/15/B | C |
| private/base/tight/trim | deadline | cap3 | -2 | — | B,C | 1.5 | -4 | -4 | -4 | 2/7/B,C | 2/7/B,C | 2/7/B,C | — |
| private/base/tight/trim | deadline | fill优快 | -3 | — | B,C,D | 5.75 | 2 | 2 | 2 | 3/7/B,C,D | 3/7/B,C,D | 4/7/B,C,D | — |
| private/base/tight/trim | deadline | split | -3 | — | B,C,D | 5.75 | 2 | 2 | 2 | 3/7/B,C,D | 3/7/B,C,D | 4/7/B,C,D | — |
| private/base/tight/trim | deadline | split_guard | -3 | — | B,C,D | 5.75 | 2 | 2 | 2 | 3/7/B,C,D | 3/7/B,C,D | 4/7/B,C,D | — |
| private/base/tight/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/trim | fill | AR/fill | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/trim | cap1 | AR/cap1 | -2 | — | A,C | 7.5 | 9 | 9 | 9 | 3/8/D | 4/12/D | 4/9/D | — |
| private/base/tight/trim | cap2 | AR/cap2 | -3 | — | A,C,D | 6 | 9 | 9 | 9 | 2/12/D | 4/14/D | 4/12/A | — |
| private/base/tight/trim | cap3 | AR/cap3 | 0 | — | — | 5 | 6 | 6 | 6 | 1/1/D | 4/10/A,B,C | 4/12/A | — |
| private/base/tight/trim | split | AR/split | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/trim | split_guard | AR/split_guard | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/trim | first_only | AR/first_only | -3 | — | B,C,D | 9.5 | 7 | 7 | 7 | 3/7/B | 4/21/B | 4/12/A,B | — |
| private/base/tight/trim | deadline | AR/deadline | -4 | — | A,B,C,D | 11 | 6 | 6 | 6 | 1/7/B | 4/21/B | 4/16/A,B | C,D |
| private/base/tight/efficiency | deadline | cap1 | -1 | — | B | 3.75 | -4 | -4 | -4 | 0 | 0 | 3/10/B | — |
| private/base/tight/efficiency | deadline | cap2 | -2 | — | B,C | 5.25 | -1 | -1 | -1 | 1/7/B | 1/7/B | 2/18/B | — |
| private/base/tight/efficiency | deadline | cap3 | -2 | — | B,C | 2.5 | 0 | 0 | 0 | 2/7/B,C | 2/7/B,C | 2/7/B,C | — |
| private/base/tight/efficiency | deadline | fill优快 | -3 | — | B,C,D | 6 | 5 | 5 | 5 | 3/7/B,C,D | 0 | 3/10/B,C,D | — |
| private/base/tight/efficiency | deadline | split | -3 | — | B,C,D | 6 | 5 | 5 | 5 | 3/7/B,C,D | 0 | 3/10/B,C,D | — |
| private/base/tight/efficiency | deadline | split_guard | -3 | — | B,C,D | 6 | 5 | 5 | 5 | 3/7/B,C,D | 0 | 3/10/B,C,D | — |
| private/base/tight/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| private/base/tight/efficiency | fill | AR/fill | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/efficiency | cap1 | AR/cap1 | -2 | — | A,C | 7.5 | 9 | 9 | 9 | 3/8/D | 4/12/D | 4/9/D | — |
| private/base/tight/efficiency | cap2 | AR/cap2 | -2 | — | A,D | 6 | 10 | 10 | 10 | 2/8/D | 4/10/D | 4/10/D | — |
| private/base/tight/efficiency | cap3 | AR/cap3 | 0 | — | — | 4.25 | 5 | 5 | 5 | 1/4/D | 4/8/D | 4/5/D | — |
| private/base/tight/efficiency | split | AR/split | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/efficiency | split_guard | AR/split_guard | 0 | — | — | 2.25 | 6 | 6 | 6 | 0 | 4/10/A,B,C,D | 4/6/A | — |
| private/base/tight/efficiency | first_only | AR/first_only | -3 | — | B,C,D | 9.75 | 10 | 10 | 10 | 3/7/B | 4/13/B | 4/15/B | — |
| private/base/tight/efficiency | deadline | AR/deadline | -4 | — | A,B,C,D | 11.25 | 9 | 9 | 9 | 1/7/B | 4/13/B | 4/19/B | C,D |
| long/base/long/ar_single | deadline | cap1 | 7 | R2,R3,R4,R5,R6,R7,L | — | 7 | -21 | -21 | -21 | 0 | 2/14/R0 | 5/42/R0 | R1 |
| long/base/long/ar_single | deadline | cap2 | 7 | R2,R3,R4,R5,R6,R7,L | — | 11 | -9 | -9 | -9 | 0 | 2/12/R0,R1 | 6/36/R0,R1 | — |
| long/base/long/ar_single | deadline | cap3 | 6 | R3,R4,R5,R6,R7,L | — | 1.111 | -22 | -22 | -19 | 0 | 3/8/R0,R1,R2 | 3/24/R0,R1,R2 | — |
| long/base/long/ar_single | deadline | cap4 | 4 | R4,R5,R6,R7 | — | 9 | -3 | -3 | -3 | 0 | 4/8/R0,R1,R2,R3 | 4/24/R0,R1,R2,R3 | — |
| long/base/long/ar_single | deadline | cap5 | 4 | R5,R6,R7,L | — | -9.667 | -27 | -27 | -24 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | cap6 | 3 | R6,R7,L | — | -4.889 | -19 | -19 | -16 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | cap7 | 1 | R7 | — | -1.444 | -11 | -11 | -8 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | cap8优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | fill | 9 | R0,R1,R2,R3,R4,R5,R6,R7,L | — | -15.667 | -16 | -16 | -13 | 1/17/L | 0 | 0 | — |
| long/base/long/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | cap1 | 7 | R1,R2,R3,R4,R5,R6,R7 | — | -16.333 | -63 | -63 | -63 | 0 | 1/14/R0 | 3/42/R0 | — |
| long/base/long/trim | deadline | cap2 | 6 | R2,R3,R4,R5,R6,R7 | — | 1 | -27 | -27 | -27 | 0 | 2/12/R0,R1 | 4/36/R0,R1 | — |
| long/base/long/trim | deadline | cap3 | 5 | R3,R4,R5,R6,R7 | — | -4.222 | -34 | -34 | -29 | 0 | 3/8/R0,R1,R2 | 3/24/R0,R1,R2 | — |
| long/base/long/trim | deadline | cap4 | 4 | R4,R5,R6,R7 | — | 5.667 | -9 | -9 | -9 | 0 | 4/8/R0,R1,R2,R3 | 4/24/R0,R1,R2,R3 | — |
| long/base/long/trim | deadline | cap5 | 3 | R5,R6,R7 | — | -11.667 | -33 | -33 | -28 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | cap6 | 2 | R6,R7 | — | -6.222 | -25 | -25 | -20 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | cap7 | 1 | R7 | — | -2.111 | -17 | -17 | -12 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | cap8优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | fill | 7 | R0,R1,R2,R3,R4,R5,R6,R7 | L | -13.333 | -16 | -16 | -11 | 1/38/L | 1/8/L | 1/8/L | — |
| long/base/long/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/trim | deadline | split_guard | 8 | R0,R1,R2,R3,R4,R5,R6,R7 | — | -15.444 | -16 | -16 | -11 | 1/19/L | 0 | 0 | — |
| long/base/long/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/trim | split_guard | split | -8 | — | R0,R1,R2,R3,R4,R5,R6,R7 | 15.444 | 16 | 16 | 11 | 0 | 1/11/L | 9/16/R0,R1,R2,R3,R4,R5,R6,R7 | L |
| long/base/long/trim | fill | AR/fill | 1 | L | — | 3.889 | 6 | 6 | 6 | 0 | 8/2/R0,R1,R2,R3,R4,R5,R6,R7 | 8/6/R0,R1,R2,R3,R4,R5,R6,R7 | — |
| long/base/long/trim | cap1 | AR/cap1 | -1 | — | R1 | 29.556 | 48 | 48 | 50 | 8/48/L | 9/50/L | 9/50/L | — |
| long/base/long/trim | cap2 | AR/cap2 | 0 | — | — | 16.222 | 24 | 24 | 26 | 7/24/L | 9/26/L | 9/26/L | — |
| long/base/long/trim | cap3 | AR/cap3 | 0 | — | — | 11.556 | 18 | 18 | 18 | 6/12/R6,R7,L | 9/14/R6,R7,L | 9/18/R6,R7 | — |
| long/base/long/trim | cap4 | AR/cap4 | -1 | — | L | 9.556 | 12 | 12 | 14 | 5/12/L | 9/14/L | 9/14/L | — |
| long/base/long/trim | cap5 | AR/cap5 | 0 | — | — | 8.222 | 12 | 12 | 12 | 4/6/R5,R6,R7,L | 9/8/R5,R6,R7,L | 9/12/R5,R6,R7 | — |
| long/base/long/trim | cap6 | AR/cap6 | 0 | — | — | 7.556 | 12 | 12 | 12 | 3/6/R6,R7,L | 9/8/R6,R7,L | 9/12/R6,R7 | — |
| long/base/long/trim | cap7 | AR/cap7 | -1 | — | L | 6.889 | 12 | 12 | 12 | 2/6/R7,L | 9/8/R7,L | 9/12/R7 | — |
| long/base/long/trim | cap8 | AR/cap8 | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/trim | split | AR/split | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/trim | split_guard | AR/split_guard | -9 | — | R0,R1,R2,R3,R4,R5,R6,R7,L | 21.667 | 22 | 22 | 19 | 0 | 9/19/L | 9/22/R0,R1,R2,R3,R4,R5,R6,R7 | L |
| long/base/long/trim | first_only | AR/first_only | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/trim | deadline | AR/deadline | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/efficiency | deadline | cap1 | 7 | R1,R2,R3,R4,R5,R6,R7 | — | -16.333 | -63 | -63 | -63 | 0 | 1/14/R0 | 3/42/R0 | — |
| long/base/long/efficiency | deadline | cap2 | 6 | R2,R3,R4,R5,R6,R7 | — | 1 | -27 | -27 | -27 | 0 | 2/12/R0,R1 | 4/36/R0,R1 | — |
| long/base/long/efficiency | deadline | cap3 | 5 | R3,R4,R5,R6,R7 | — | -4.222 | -34 | -34 | -29 | 0 | 3/8/R0,R1,R2 | 3/24/R0,R1,R2 | — |
| long/base/long/efficiency | deadline | cap4 | 4 | R4,R5,R6,R7 | — | 5.667 | -9 | -9 | -9 | 0 | 4/8/R0,R1,R2,R3 | 4/24/R0,R1,R2,R3 | — |
| long/base/long/efficiency | deadline | cap5 | 3 | R5,R6,R7 | — | -11.667 | -33 | -33 | -28 | 0 | 0 | 0 | — |
| long/base/long/efficiency | deadline | cap6 | 2 | R6,R7 | — | -6.222 | -25 | -25 | -20 | 0 | 0 | 0 | — |
| long/base/long/efficiency | deadline | cap7 | 1 | R7 | — | -2.111 | -17 | -17 | -12 | 0 | 0 | 0 | — |
| long/base/long/efficiency | deadline | cap8优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/efficiency | deadline | fill | 7 | R0,R1,R2,R3,R4,R5,R6,R7 | L | -13.333 | -16 | -16 | -11 | 1/38/L | 1/8/L | 1/8/L | — |
| long/base/long/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/efficiency | deadline | split_guard | 8 | R0,R1,R2,R3,R4,R5,R6,R7 | — | -15.444 | -16 | -16 | -11 | 1/19/L | 0 | 0 | — |
| long/base/long/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| long/base/long/efficiency | split_guard | split | -8 | — | R0,R1,R2,R3,R4,R5,R6,R7 | 15.444 | 16 | 16 | 11 | 0 | 1/11/L | 9/16/R0,R1,R2,R3,R4,R5,R6,R7 | L |
| long/base/long/efficiency | fill | AR/fill | 1 | L | — | 3.889 | 6 | 6 | 6 | 0 | 8/2/R0,R1,R2,R3,R4,R5,R6,R7 | 8/6/R0,R1,R2,R3,R4,R5,R6,R7 | — |
| long/base/long/efficiency | cap1 | AR/cap1 | -1 | — | R1 | 29.556 | 48 | 48 | 50 | 8/48/L | 9/50/L | 9/50/L | — |
| long/base/long/efficiency | cap2 | AR/cap2 | 0 | — | — | 16.222 | 24 | 24 | 26 | 7/24/L | 9/26/L | 9/26/L | — |
| long/base/long/efficiency | cap3 | AR/cap3 | 0 | — | — | 11.556 | 18 | 18 | 18 | 6/12/R6,R7,L | 9/14/R6,R7,L | 9/18/R6,R7 | — |
| long/base/long/efficiency | cap4 | AR/cap4 | -1 | — | L | 9.556 | 12 | 12 | 14 | 5/12/L | 9/14/L | 9/14/L | — |
| long/base/long/efficiency | cap5 | AR/cap5 | 0 | — | — | 8.222 | 12 | 12 | 12 | 4/6/R5,R6,R7,L | 9/8/R5,R6,R7,L | 9/12/R5,R6,R7 | — |
| long/base/long/efficiency | cap6 | AR/cap6 | 0 | — | — | 7.556 | 12 | 12 | 12 | 3/6/R6,R7,L | 9/8/R6,R7,L | 9/12/R6,R7 | — |
| long/base/long/efficiency | cap7 | AR/cap7 | -1 | — | L | 6.889 | 12 | 12 | 12 | 2/6/R7,L | 9/8/R7,L | 9/12/R7 | — |
| long/base/long/efficiency | cap8 | AR/cap8 | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/efficiency | split | AR/split | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/efficiency | split_guard | AR/split_guard | -9 | — | R0,R1,R2,R3,R4,R5,R6,R7,L | 21.667 | 22 | 22 | 19 | 0 | 9/19/L | 9/22/R0,R1,R2,R3,R4,R5,R6,R7 | L |
| long/base/long/efficiency | first_only | AR/first_only | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| long/base/long/efficiency | deadline | AR/deadline | -1 | — | L | 6.222 | 6 | 6 | 8 | 1/6/L | 9/8/L | 9/8/L | — |
| mixed/bins/wide/ar_single | deadline | cap1优 | 0 | — | — | -26.111 | -70 | -85 | -85 | 0 | 2/6/Q4,Q21 | 8/42/Q26 | — |
| mixed/bins/wide/ar_single | deadline | cap2优 | 0 | — | — | -3 | -20 | -29 | -29 | 0 | 4/4/Q4,Q5,Q21,Q26 | 16/36/Q26 | — |
| mixed/bins/wide/ar_single | deadline | cap3优 | 0 | — | — | -43.361 | -80 | -83 | -83 | 0 | 0 | 0 | — |
| mixed/bins/wide/ar_single | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | deadline | cap1优 | 0 | — | — | -59.222 | -159 | -170 | -170 | 0 | 2/24/Q4,Q21 | 5/52/Q4,Q21 | — |
| mixed/bins/wide/trim | deadline | cap2优 | 0 | — | — | 5.167 | -24 | -22 | -22 | 0 | 4/16/Q4,Q5,Q21,Q26 | 17/48/Q5,Q26,Q22 | — |
| mixed/bins/wide/trim | deadline | cap3优快 | 0 | — | — | 32.278 | 42 | 34 | 34 | 16/48/Q12,Q16,Q33 | 21/56/Q14 | 33/88/Q15 | Q1,Q2,Q20 |
| mixed/bins/wide/trim | deadline | fill优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/trim | fill | AR/fill | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/wide/trim | cap1 | AR/cap1 | 0 | — | — | 165.167 | 306 | 311 | 311 | 34/290/Q32 | 36/303/Q32 | 36/311/Q32 | — |
| mixed/bins/wide/trim | cap2 | AR/cap2 | 0 | — | — | 123.889 | 221 | 219 | 219 | 32/197/Q12 | 36/216/Q12 | 36/221/Q12,Q16 | — |
| mixed/bins/wide/trim | cap3 | AR/cap3 | 0 | — | — | 56.417 | 95 | 109 | 109 | 30/89/Q34 | 36/117/Q32 | 36/109/Q32 | — |
| mixed/bins/wide/trim | split | AR/split | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/wide/trim | split_guard | AR/split_guard | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/wide/trim | first_only | AR/first_only | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/wide/trim | deadline | AR/deadline | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/wide/efficiency | deadline | cap1优 | 0 | — | — | -130 | -270 | -284 | -284 | 0 | 2/8/Q4,Q21 | 4/46/Q26 | — |
| mixed/bins/wide/efficiency | deadline | cap2优 | 0 | — | — | -44.833 | -101 | -112 | -112 | 0 | 4/8/Q4,Q5,Q21,Q26 | 4/40/Q26 | — |
| mixed/bins/wide/efficiency | deadline | cap3优 | 0 | — | — | -2.056 | -29 | -24 | -24 | 3/24/Q7,Q27 | 3/24/Q7,Q27 | 14/48/Q26 | — |
| mixed/bins/wide/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/wide/efficiency | fill | AR/fill | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/wide/efficiency | cap1 | AR/cap1 | 0 | — | — | 162 | 300 | 305 | 305 | 34/284/Q32 | 36/297/Q32 | 36/305/Q32 | — |
| mixed/bins/wide/efficiency | cap2 | AR/cap2 | 0 | — | — | 99.944 | 181 | 189 | 189 | 32/166/Q30 | 36/177/Q30 | 36/189/Q32 | — |
| mixed/bins/wide/efficiency | cap3 | AR/cap3 | 0 | — | — | 16.806 | 49 | 47 | 47 | 22/39/Q30 | 36/54/Q30 | 27/49/Q30 | Q6,Q27,Q18 |
| mixed/bins/wide/efficiency | split | AR/split | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/wide/efficiency | split_guard | AR/split_guard | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/wide/efficiency | first_only | AR/first_only | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/wide/efficiency | deadline | AR/deadline | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/uniform/ar_single | deadline | cap1 | 4 | Q3,Q9,Q23,Q25 | — | -26.972 | -63 | -81 | -81 | 0 | 2/6/Q4,Q21 | 6/42/Q26 | — |
| mixed/bins/uniform/ar_single | deadline | cap2 | 2 | Q9,Q25 | — | -3.861 | -13 | -25 | -25 | 1/6/Q16 | 5/4/Q4,Q5,Q16,Q21,Q26 | 13/36/Q26 | — |
| mixed/bins/uniform/ar_single | deadline | cap3 | 2 | Q9,Q25 | — | -44.222 | -73 | -79 | -79 | 0 | 0 | 0 | — |
| mixed/bins/uniform/ar_single | deadline | fill优快 | 0 | — | — | -0.861 | 7 | 4 | 4 | 16/30/Q16 | 16/28/Q16 | 11/25/Q20 | — |
| mixed/bins/uniform/ar_single | deadline | split | 0 | — | — | -0.861 | 7 | 4 | 4 | 16/30/Q16 | 16/28/Q16 | 11/25/Q20 | — |
| mixed/bins/uniform/ar_single | deadline | split_guard | 0 | — | — | -0.861 | 7 | 4 | 4 | 16/30/Q16 | 16/28/Q16 | 11/25/Q20 | — |
| mixed/bins/uniform/ar_single | deadline | first_only | 0 | — | — | -0.861 | 7 | 4 | 4 | 16/30/Q16 | 16/28/Q16 | 11/25/Q20 | — |
| mixed/bins/uniform/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | deadline | cap1 | 6 | Q5,Q3,Q9,Q26,Q23,Q25 | — | -59.222 | -159 | -170 | -170 | 0 | 2/24/Q4,Q21 | 5/52/Q4,Q21 | — |
| mixed/bins/uniform/trim | deadline | cap2 | 4 | Q3,Q9,Q23,Q25 | — | 5.167 | -24 | -22 | -22 | 0 | 4/16/Q4,Q5,Q21,Q26 | 17/48/Q5,Q26,Q22 | — |
| mixed/bins/uniform/trim | deadline | cap3快 | 2 | Q9,Q25 | — | 32.278 | 42 | 34 | 34 | 16/48/Q12,Q16,Q33 | 21/56/Q14 | 33/88/Q15 | Q1,Q2,Q20 |
| mixed/bins/uniform/trim | deadline | fill优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/trim | fill | AR/fill | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/uniform/trim | cap1 | AR/cap1 | -2 | — | Q5,Q26 | 165.167 | 306 | 311 | 311 | 34/290/Q32 | 36/303/Q32 | 36/311/Q32 | — |
| mixed/bins/uniform/trim | cap2 | AR/cap2 | -2 | — | Q3,Q23 | 123.889 | 221 | 219 | 219 | 32/197/Q12 | 36/216/Q12 | 36/221/Q12,Q16 | — |
| mixed/bins/uniform/trim | cap3 | AR/cap3 | 0 | — | — | 56.417 | 95 | 109 | 109 | 30/89/Q34 | 36/117/Q32 | 36/109/Q32 | — |
| mixed/bins/uniform/trim | split | AR/split | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/uniform/trim | split_guard | AR/split_guard | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/uniform/trim | first_only | AR/first_only | 0 | — | — | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/uniform/trim | deadline | AR/deadline | 0 | — | — | 132.917 | 210 | 222 | 222 | 28/185/Q32 | 36/216/Q32 | 36/226/Q12 | — |
| mixed/bins/uniform/efficiency | deadline | cap1 | 6 | Q5,Q3,Q9,Q26,Q23,Q25 | — | -130.056 | -270 | -284 | -284 | 0 | 2/8/Q4,Q21 | 4/46/Q26 | — |
| mixed/bins/uniform/efficiency | deadline | cap2 | 4 | Q3,Q9,Q23,Q25 | — | -44.889 | -101 | -112 | -112 | 0 | 4/8/Q4,Q5,Q21,Q26 | 4/40/Q26 | — |
| mixed/bins/uniform/efficiency | deadline | cap3 | 2 | Q9,Q25 | — | -2.111 | -29 | -24 | -24 | 3/24/Q7,Q27 | 3/24/Q7,Q27 | 13/48/Q26 | — |
| mixed/bins/uniform/efficiency | deadline | fill优快 | 0 | — | — | -0.056 | 0 | 0 | 0 | 1/16/Q16 | 1/8/Q16 | 1/8/Q16 | — |
| mixed/bins/uniform/efficiency | deadline | split | 0 | — | — | -0.056 | 0 | 0 | 0 | 1/16/Q16 | 1/8/Q16 | 1/8/Q16 | — |
| mixed/bins/uniform/efficiency | deadline | split_guard | 0 | — | — | -0.056 | 0 | 0 | 0 | 1/16/Q16 | 1/8/Q16 | 1/8/Q16 | — |
| mixed/bins/uniform/efficiency | deadline | first_only | 0 | — | — | -0.056 | 0 | 0 | 0 | 1/16/Q16 | 1/8/Q16 | 1/8/Q16 | — |
| mixed/bins/uniform/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/uniform/efficiency | fill | AR/fill | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/uniform/efficiency | cap1 | AR/cap1 | -2 | — | Q5,Q26 | 162 | 300 | 305 | 305 | 34/284/Q32 | 36/297/Q32 | 36/305/Q32 | — |
| mixed/bins/uniform/efficiency | cap2 | AR/cap2 | -2 | — | Q3,Q23 | 99.944 | 181 | 189 | 189 | 32/166/Q30 | 36/177/Q30 | 36/189/Q32 | — |
| mixed/bins/uniform/efficiency | cap3 | AR/cap3 | 0 | — | — | 16.806 | 49 | 47 | 47 | 22/39/Q30 | 36/54/Q30 | 27/49/Q30 | Q6,Q27,Q18 |
| mixed/bins/uniform/efficiency | split | AR/split | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/uniform/efficiency | split_guard | AR/split_guard | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/uniform/efficiency | first_only | AR/first_only | 0 | — | — | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/uniform/efficiency | deadline | AR/deadline | 0 | — | — | 58.917 | 93 | 102 | 102 | 28/89/Q32 | 36/104/Q32 | 36/106/Q12 | — |
| mixed/bins/tiered/ar_single | deadline | cap1 | 4 | Q3,Q9,Q23,Q25 | — | -26.861 | -55 | -63 | -63 | 0 | 2/6/Q4,Q21 | 6/42/Q26 | — |
| mixed/bins/tiered/ar_single | deadline | cap2 | 2 | Q3,Q23 | — | -3.75 | -5 | -7 | -7 | 1/14/Q16 | 5/12/Q16 | 6/36/Q26 | — |
| mixed/bins/tiered/ar_single | deadline | cap3优 | 0 | — | — | -44.111 | -65 | -61 | -61 | 0 | 0 | 0 | — |
| mixed/bins/tiered/ar_single | deadline | fill优快 | 0 | — | — | -0.75 | 15 | 22 | 22 | 24/42/Q32 | 24/36/Q16,Q32 | 13/24/Q16 | — |
| mixed/bins/tiered/ar_single | deadline | split | 0 | — | — | -0.75 | 15 | 22 | 22 | 24/42/Q32 | 24/36/Q16,Q32 | 13/24/Q16 | — |
| mixed/bins/tiered/ar_single | deadline | split_guard | 0 | — | — | -0.75 | 15 | 22 | 22 | 24/42/Q32 | 24/36/Q16,Q32 | 13/24/Q16 | — |
| mixed/bins/tiered/ar_single | deadline | first_only | 0 | — | — | -0.75 | 15 | 22 | 22 | 24/42/Q32 | 24/36/Q16,Q32 | 13/24/Q16 | — |
| mixed/bins/tiered/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | deadline | cap1优 | 0 | Q9,Q25 | Q4,Q21 | -59.222 | -159 | -170 | -170 | 0 | 2/24/Q4,Q21 | 5/52/Q4,Q21 | — |
| mixed/bins/tiered/trim | deadline | cap2 | 2 | Q9,Q25 | — | 5.167 | -24 | -22 | -22 | 0 | 4/16/Q4,Q5,Q21,Q26 | 17/48/Q5,Q26,Q22 | — |
| mixed/bins/tiered/trim | deadline | cap3快 | 2 | Q9,Q25 | — | 32.278 | 42 | 34 | 34 | 16/48/Q12,Q16,Q33 | 21/56/Q14 | 33/88/Q15 | Q1,Q2,Q20 |
| mixed/bins/tiered/trim | deadline | fill优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/trim | fill | AR/fill | -4 | — | Q4,Q3,Q21,Q23 | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/tiered/trim | cap1 | AR/cap1 | 0 | — | — | 165.167 | 306 | 311 | 311 | 34/290/Q32 | 36/303/Q32 | 36/311/Q32 | — |
| mixed/bins/tiered/trim | cap2 | AR/cap2 | -4 | — | Q4,Q9,Q21,Q25 | 123.889 | 221 | 219 | 219 | 32/197/Q12 | 36/216/Q12 | 36/221/Q12,Q16 | — |
| mixed/bins/tiered/trim | cap3 | AR/cap3 | -6 | — | Q4,Q3,Q9,Q21,Q23,Q25 | 56.417 | 95 | 109 | 109 | 30/89/Q34 | 36/117/Q32 | 36/109/Q32 | — |
| mixed/bins/tiered/trim | split | AR/split | -4 | — | Q4,Q3,Q21,Q23 | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/tiered/trim | split_guard | AR/split_guard | -4 | — | Q4,Q3,Q21,Q23 | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/tiered/trim | first_only | AR/first_only | -4 | — | Q4,Q3,Q21,Q23 | 132.056 | 217 | 226 | 226 | 28/183/Q32 | 36/214/Q32 | 36/226/Q32 | — |
| mixed/bins/tiered/trim | deadline | AR/deadline | -4 | — | Q4,Q3,Q21,Q23 | 132.806 | 202 | 204 | 204 | 28/154/Q12 | 36/191/Q12 | 36/218/Q12 | — |
| mixed/bins/tiered/efficiency | deadline | cap1优 | 0 | Q9,Q25 | Q4,Q21 | -127.778 | -270 | -282 | -282 | 0 | 2/8/Q4,Q21 | 4/46/Q26 | — |
| mixed/bins/tiered/efficiency | deadline | cap2优 | 0 | Q9,Q25 | Q4,Q21 | -42.611 | -101 | -110 | -110 | 0 | 4/8/Q4,Q5,Q21,Q26 | 5/40/Q26 | — |
| mixed/bins/tiered/efficiency | deadline | cap3 | 2 | Q9,Q25 | — | 0.167 | -29 | -22 | -22 | 3/32/Q6 | 3/32/Q6 | 15/48/Q26 | — |
| mixed/bins/tiered/efficiency | deadline | fill优快 | 0 | — | — | 2.222 | 0 | 2 | 2 | 11/16/Q6,Q0,Q10,Q15,Q16,Q20,Q22,Q31,Q28,Q34,Q30 | 11/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | 12/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | — |
| mixed/bins/tiered/efficiency | deadline | split | 0 | — | — | 2.222 | 0 | 2 | 2 | 11/16/Q6,Q0,Q10,Q15,Q16,Q20,Q22,Q31,Q28,Q34,Q30 | 11/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | 12/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | — |
| mixed/bins/tiered/efficiency | deadline | split_guard | 0 | — | — | 2.222 | 0 | 2 | 2 | 11/16/Q6,Q0,Q10,Q15,Q16,Q20,Q22,Q31,Q28,Q34,Q30 | 11/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | 12/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | — |
| mixed/bins/tiered/efficiency | deadline | first_only | 0 | — | — | 2.222 | 0 | 2 | 2 | 11/16/Q6,Q0,Q10,Q15,Q16,Q20,Q22,Q31,Q28,Q34,Q30 | 11/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | 12/16/Q6,Q0,Q10,Q15,Q20,Q22,Q31,Q28,Q34,Q30 | — |
| mixed/bins/tiered/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/bins/tiered/efficiency | fill | AR/fill | -4 | — | Q4,Q3,Q21,Q23 | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/tiered/efficiency | cap1 | AR/cap1 | 0 | — | — | 162 | 300 | 305 | 305 | 34/284/Q32 | 36/297/Q32 | 36/305/Q32 | — |
| mixed/bins/tiered/efficiency | cap2 | AR/cap2 | -2 | — | Q9,Q25 | 99.944 | 181 | 189 | 189 | 32/166/Q30 | 36/177/Q30 | 36/189/Q32 | — |
| mixed/bins/tiered/efficiency | cap3 | AR/cap3 | -6 | — | Q4,Q3,Q9,Q21,Q23,Q25 | 16.806 | 49 | 47 | 47 | 22/39/Q30 | 36/54/Q30 | 27/49/Q30 | Q6,Q27,Q18 |
| mixed/bins/tiered/efficiency | split | AR/split | -4 | — | Q4,Q3,Q21,Q23 | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/tiered/efficiency | split_guard | AR/split_guard | -4 | — | Q4,Q3,Q21,Q23 | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/tiered/efficiency | first_only | AR/first_only | -4 | — | Q4,Q3,Q21,Q23 | 58.111 | 100 | 106 | 106 | 28/87/Q32 | 36/102/Q32 | 36/106/Q32 | — |
| mixed/bins/tiered/efficiency | deadline | AR/deadline | -4 | — | Q4,Q3,Q21,Q23 | 61.083 | 85 | 86 | 86 | 28/50/Q12,Q16 | 36/71/Q12 | 36/111/Q33 | — |
| mixed/no4/wide/ar_single | deadline | cap1优 | 0 | — | — | -23.111 | -50 | -56 | -56 | 0 | 2/2/Q4,Q21 | 5/10/Q4 | — |
| mixed/no4/wide/ar_single | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/ar_single | deadline | cap3优 | 0 | — | — | -216.583 | -356 | -350 | -350 | 2/25/Q3 | 2/13/Q3 | 0 | — |
| mixed/no4/wide/ar_single | deadline | fill优 | 0 | — | — | -134.111 | -204 | -195 | -195 | 4/45/Q25 | 4/33/Q25 | 0 | — |
| mixed/no4/wide/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/ar_single | deadline | split_guard | 0 | — | — | -123.889 | -195 | -181 | -181 | 5/40/Q25 | 4/28/Q25 | 0 | — |
| mixed/no4/wide/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/ar_single | split_guard | split | 0 | — | — | 123.889 | 195 | 181 | 181 | 27/161/Q16 | 28/161/Q12,Q16 | 36/217/Q33 | Q24 |
| mixed/no4/wide/trim | deadline | cap1优 | 0 | — | — | -195.444 | -404 | -450 | -450 | 0 | 2/16/Q4,Q21 | 4/44/Q4,Q21 | — |
| mixed/no4/wide/trim | deadline | cap2优 | 0 | — | — | -8.833 | -56 | -46 | -46 | 0 | 4/16/Q4,Q5,Q21,Q26 | 11/48/Q5,Q26 | — |
| mixed/no4/wide/trim | deadline | cap3优快 | 0 | — | — | 31.611 | 42 | 26 | 26 | 16/48/Q12,Q16,Q33 | 21/56/Q14 | 33/88/Q15 | Q1,Q2,Q20 |
| mixed/no4/wide/trim | deadline | fill优 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/trim | fill | AR/fill | 0 | — | — | -4.833 | -7 | 10 | 10 | 11/30/Q22 | 29/44/Q11 | 15/30/Q24 | Q8,Q6,Q0,Q10,Q15,Q12,Q16,Q27,Q18,Q32 |
| mixed/no4/wide/trim | cap1 | AR/cap1 | 0 | — | — | 301.611 | 551 | 599 | 599 | 34/554/Q32 | 36/575/Q32 | 36/599/Q32 | — |
| mixed/no4/wide/trim | cap2 | AR/cap2 | 0 | — | — | 138.111 | 253 | 251 | 251 | 32/221/Q12 | 36/240/Q12 | 36/253/Q12,Q16 | — |
| mixed/no4/wide/trim | cap3 | AR/cap3 | 0 | — | — | -118.917 | -201 | -171 | -171 | 0 | 7/23/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | Q25 |
| mixed/no4/wide/trim | split | AR/split | 0 | — | — | 129.278 | 197 | 205 | 205 | 28/149/Q12 | 34/184/Q12 | 36/205/Q32 | Q3,Q23 |
| mixed/no4/wide/trim | split_guard | AR/split_guard | 0 | — | — | 5.389 | 2 | 24 | 24 | 16/49/Q22 | 34/56/Q22 | 21/54/Q24 | Q3,Q9,Q0,Q10,Q16,Q23,Q25,Q27,Q19,Q18,Q29,Q31,Q35 |
| mixed/no4/wide/trim | first_only | AR/first_only | 0 | — | — | 129.278 | 197 | 205 | 205 | 28/149/Q12 | 34/184/Q12 | 36/205/Q32 | Q3,Q23 |
| mixed/no4/wide/trim | deadline | AR/deadline | 0 | — | — | 129.278 | 197 | 205 | 205 | 28/149/Q12 | 34/184/Q12 | 36/205/Q32 | Q3,Q23 |
| mixed/no4/wide/efficiency | deadline | cap1优 | 0 | — | — | -169.556 | -327 | -366 | -366 | 0 | 2/12/Q4,Q21 | 4/38/Q4,Q26 | — |
| mixed/no4/wide/efficiency | deadline | cap2优 | 0 | — | — | -70.611 | -137 | -144 | -144 | 0 | 0 | 4/36/Q26 | — |
| mixed/no4/wide/efficiency | deadline | cap3优 | 0 | — | — | -2.222 | -16 | -22 | -22 | 2/24/Q7,Q27 | 2/24/Q7,Q27 | 12/48/Q26 | — |
| mixed/no4/wide/efficiency | deadline | fill优快 | 0 | — | — | 0.056 | 2 | 0 | 0 | 1/12/Q16 | 1/12/Q16 | 2/12/Q16 | — |
| mixed/no4/wide/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/wide/efficiency | fill | AR/fill | 0 | — | — | -78.722 | -121 | -112 | -112 | 0 | 8/7/Q4,Q5,Q3,Q9,Q21,Q26,Q23,Q25 | 0 | — |
| mixed/no4/wide/efficiency | cap1 | AR/cap1 | 0 | — | — | 201.889 | 362 | 393 | 393 | 34/362/Q32 | 36/371/Q32 | 36/393/Q32 | — |
| mixed/no4/wide/efficiency | cap2 | AR/cap2 | 0 | — | — | 126.056 | 222 | 227 | 227 | 32/204/Q16 | 36/223/Q16 | 36/227/Q16,Q32 | — |
| mixed/no4/wide/efficiency | cap3 | AR/cap3 | 0 | — | — | -158.917 | -255 | -245 | -245 | 0 | 6/7/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | — |
| mixed/no4/wide/efficiency | split | AR/split | 0 | — | — | 55.444 | 85 | 83 | 83 | 24/60/Q16 | 32/79/Q16 | 36/98/Q33 | Q2,Q24,Q22 |
| mixed/no4/wide/efficiency | split_guard | AR/split_guard | 0 | — | — | -68.444 | -110 | -98 | -98 | 0 | 9/19/Q4,Q5,Q21,Q26 | 0 | Q3,Q9,Q8,Q23,Q25 |
| mixed/no4/wide/efficiency | first_only | AR/first_only | 0 | — | — | 55.444 | 85 | 83 | 83 | 24/60/Q16 | 32/79/Q16 | 36/98/Q33 | Q2,Q24,Q22 |
| mixed/no4/wide/efficiency | deadline | AR/deadline | 0 | — | — | 55.444 | 85 | 83 | 83 | 24/60/Q16 | 32/79/Q16 | 36/98/Q33 | Q2,Q24,Q22 |
| mixed/no4/uniform/ar_single | deadline | cap1 | 2 | Q3,Q23 | — | -23.361 | -48 | -54 | -54 | 0 | 2/2/Q4,Q21 | 5/10/Q4 | — |
| mixed/no4/uniform/ar_single | deadline | cap2快 | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/uniform/ar_single | deadline | cap3 | 0 | — | — | -216.833 | -354 | -348 | -348 | 2/25/Q3 | 2/13/Q3 | 0 | — |
| mixed/no4/uniform/ar_single | deadline | fill优 | -2 | — | Q9,Q25 | -134.361 | -202 | -193 | -193 | 4/45/Q25 | 4/33/Q25 | 0 | — |
| mixed/no4/uniform/ar_single | deadline | split | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/uniform/ar_single | deadline | split_guard | -2 | — | Q9,Q25 | -124.139 | -193 | -179 | -179 | 5/40/Q25 | 4/28/Q25 | 0 | — |
| mixed/no4/uniform/ar_single | deadline | first_only | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/uniform/ar_single | split_guard | split | 2 | Q9,Q25 | — | 123.889 | 195 | 181 | 181 | 27/161/Q16 | 28/161/Q12,Q16 | 36/217/Q33 | Q24 |
| mixed/no4/uniform/trim | deadline | cap1 | 6 | Q5,Q3,Q9,Q26,Q23,Q25 | — | -190.833 | -372 | -404 | -404 | 0 | 2/16/Q4,Q21 | 4/44/Q4,Q21 | — |
| mixed/no4/uniform/trim | deadline | cap2 | 4 | Q3,Q9,Q23,Q25 | — | -4.222 | -24 | 0 | 0 | 0 | 4/16/Q4,Q5,Q21,Q26 | 5/48/Q5,Q26 | — |
| mixed/no4/uniform/trim | deadline | cap3快 | 2 | Q9,Q25 | — | 36.222 | 74 | 72 | 72 | 25/112/Q15 | 25/96/Q15 | 31/96/Q15 | — |
| mixed/no4/uniform/trim | deadline | fill优 | 0 | — | — | 4.611 | 32 | 46 | 46 | 25/104/Q34 | 25/88/Q34 | 16/56/Q31 | — |
| mixed/no4/uniform/trim | deadline | split | 0 | — | — | 4.611 | 32 | 46 | 46 | 25/104/Q34 | 25/88/Q34 | 16/56/Q31 | — |
| mixed/no4/uniform/trim | deadline | split_guard | 0 | — | — | 4.611 | 32 | 46 | 46 | 25/104/Q34 | 25/88/Q34 | 16/56/Q31 | — |
| mixed/no4/uniform/trim | deadline | first_only | 0 | — | — | 3.056 | 32 | 38 | 38 | 25/80/Q15,Q30 | 25/64/Q15,Q30 | 14/40/Q20 | — |
| mixed/no4/uniform/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/uniform/trim | fill | AR/fill | 0 | — | — | -4.833 | -7 | 10 | 10 | 11/30/Q22 | 29/44/Q11 | 15/30/Q24 | Q8,Q6,Q0,Q10,Q15,Q12,Q16,Q27,Q18,Q32 |
| mixed/no4/uniform/trim | cap1 | AR/cap1 | -2 | — | Q5,Q26 | 301.611 | 551 | 599 | 599 | 34/554/Q32 | 36/575/Q32 | 36/599/Q32 | — |
| mixed/no4/uniform/trim | cap2 | AR/cap2 | -2 | — | Q3,Q23 | 138.111 | 253 | 251 | 251 | 32/221/Q12 | 36/240/Q12 | 36/253/Q12,Q16 | — |
| mixed/no4/uniform/trim | cap3 | AR/cap3 | 0 | — | — | -118.917 | -201 | -171 | -171 | 0 | 7/23/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | Q25 |
| mixed/no4/uniform/trim | split | AR/split | 2 | Q9,Q25 | — | 129.278 | 197 | 205 | 205 | 28/149/Q12 | 34/184/Q12 | 36/205/Q32 | Q3,Q23 |
| mixed/no4/uniform/trim | split_guard | AR/split_guard | 0 | — | — | 5.389 | 2 | 24 | 24 | 16/49/Q22 | 34/56/Q22 | 21/54/Q24 | Q3,Q9,Q0,Q10,Q16,Q23,Q25,Q27,Q19,Q18,Q29,Q31,Q35 |
| mixed/no4/uniform/trim | first_only | AR/first_only | 2 | Q9,Q25 | — | 130.833 | 197 | 213 | 213 | 28/149/Q12 | 34/184/Q12 | 36/213/Q32 | Q3,Q23 |
| mixed/no4/uniform/trim | deadline | AR/deadline | 2 | Q9,Q25 | — | 134.139 | 227 | 249 | 249 | 28/206/Q30 | 34/225/Q30,Q32 | 36/249/Q32 | Q3,Q23 |
| mixed/no4/uniform/efficiency | deadline | cap1 | 5 | Q5,Q3,Q9,Q23,Q25 | — | -135.944 | -238 | -270 | -270 | 0 | 2/12/Q4,Q21 | 4/38/Q4,Q26 | — |
| mixed/no4/uniform/efficiency | deadline | cap2 | 4 | Q3,Q9,Q23,Q25 | — | -37 | -48 | -48 | -48 | 0 | 0 | 4/36/Q26 | — |
| mixed/no4/uniform/efficiency | deadline | cap3 | 2 | Q9,Q25 | — | 31.389 | 73 | 74 | 74 | 25/84/Q15,Q12,Q16,Q34,Q32 | 25/84/Q15,Q12,Q16,Q34,Q32 | 30/84/Q12,Q16 | — |
| mixed/no4/uniform/efficiency | deadline | fill优快 | 0 | — | — | 33.667 | 91 | 96 | 96 | 23/132/Q30 | 23/132/Q30 | 23/108/Q30 | — |
| mixed/no4/uniform/efficiency | deadline | split | 0 | — | — | 33.611 | 89 | 96 | 96 | 23/132/Q30 | 23/132/Q30 | 23/108/Q30 | — |
| mixed/no4/uniform/efficiency | deadline | split_guard | 0 | — | — | 33.611 | 89 | 96 | 96 | 23/132/Q30 | 23/132/Q30 | 23/108/Q30 | — |
| mixed/no4/uniform/efficiency | deadline | first_only | 0 | — | — | 25.333 | 74 | 84 | 84 | 23/108/Q30,Q32 | 23/108/Q30,Q32 | 22/84/Q12,Q16,Q30,Q32 | — |
| mixed/no4/uniform/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/uniform/efficiency | fill | AR/fill | 0 | — | — | -78.722 | -121 | -112 | -112 | 0 | 8/7/Q4,Q5,Q3,Q9,Q21,Q26,Q23,Q25 | 0 | — |
| mixed/no4/uniform/efficiency | cap1 | AR/cap1 | -1 | — | Q5 | 201.889 | 362 | 393 | 393 | 34/362/Q32 | 36/371/Q32 | 36/393/Q32 | — |
| mixed/no4/uniform/efficiency | cap2 | AR/cap2 | -2 | — | Q3,Q23 | 126.056 | 222 | 227 | 227 | 32/204/Q16 | 36/223/Q16 | 36/227/Q16,Q32 | — |
| mixed/no4/uniform/efficiency | cap3 | AR/cap3 | 0 | — | — | -158.917 | -255 | -245 | -245 | 0 | 6/7/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | — |
| mixed/no4/uniform/efficiency | split | AR/split | 2 | Q9,Q25 | — | 55.444 | 85 | 83 | 83 | 24/60/Q16 | 32/79/Q16 | 36/98/Q33 | Q2,Q24,Q22 |
| mixed/no4/uniform/efficiency | split_guard | AR/split_guard | 0 | — | — | -68.444 | -110 | -98 | -98 | 0 | 9/19/Q4,Q5,Q21,Q26 | 0 | Q3,Q9,Q8,Q23,Q25 |
| mixed/no4/uniform/efficiency | first_only | AR/first_only | 2 | Q9,Q25 | — | 63.722 | 100 | 95 | 95 | 26/72/Q16 | 32/91/Q16 | 36/122/Q33 | Q24,Q29 |
| mixed/no4/uniform/efficiency | deadline | AR/deadline | 2 | Q9,Q25 | — | 89.306 | 172 | 177 | 177 | 27/146/Q30 | 32/165/Q30,Q32 | 36/183/Q12 | Q24 |
| mixed/no4/tiered/ar_single | deadline | cap1 | 2 | Q9,Q25 | — | -23.361 | -48 | -54 | -54 | 0 | 2/2/Q4,Q21 | 5/10/Q4 | — |
| mixed/no4/tiered/ar_single | deadline | cap2优快 | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/tiered/ar_single | deadline | cap3 | 4 | Q4,Q9,Q21,Q25 | — | -216.833 | -354 | -348 | -348 | 2/25/Q3 | 2/13/Q3 | 0 | — |
| mixed/no4/tiered/ar_single | deadline | fill | 2 | Q4,Q21 | — | -134.361 | -202 | -193 | -193 | 4/45/Q25 | 4/33/Q25 | 0 | — |
| mixed/no4/tiered/ar_single | deadline | split | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/tiered/ar_single | deadline | split_guard | 2 | Q4,Q21 | — | -124.139 | -193 | -179 | -179 | 5/40/Q25 | 4/28/Q25 | 0 | — |
| mixed/no4/tiered/ar_single | deadline | first_only | 0 | — | — | -0.25 | 2 | 2 | 2 | 2/21/Q16 | 2/19/Q16 | 2/7/Q16 | — |
| mixed/no4/tiered/ar_single | split_guard | split | -2 | — | Q4,Q21 | 123.889 | 195 | 181 | 181 | 27/161/Q16 | 28/161/Q12,Q16 | 36/217/Q33 | Q24 |
| mixed/no4/tiered/trim | deadline | cap1 | 0 | — | — | -195.278 | -372 | -404 | -404 | 0 | 0 | 3/28/Q4,Q21 | — |
| mixed/no4/tiered/trim | deadline | cap2 | 0 | — | — | -8.667 | -24 | 0 | 0 | 0 | 0 | 7/32/Q5,Q26 | — |
| mixed/no4/tiered/trim | deadline | cap3快 | 0 | — | — | 31.778 | 74 | 72 | 72 | 27/112/Q15 | 26/96/Q15 | 27/96/Q15 | — |
| mixed/no4/tiered/trim | deadline | fill优 | -2 | — | Q9,Q25 | 0.167 | 32 | 46 | 46 | 28/104/Q34 | 27/88/Q34 | 16/46/Q32 | — |
| mixed/no4/tiered/trim | deadline | split | -2 | — | Q9,Q25 | 0.167 | 32 | 46 | 46 | 28/104/Q34 | 27/88/Q34 | 16/46/Q32 | — |
| mixed/no4/tiered/trim | deadline | split_guard | -2 | — | Q9,Q25 | 0.167 | 32 | 46 | 46 | 28/104/Q34 | 27/88/Q34 | 16/46/Q32 | — |
| mixed/no4/tiered/trim | deadline | first_only | 0 | — | — | -0.5 | 32 | 38 | 38 | 23/80/Q15 | 23/64/Q15 | 11/38/Q32 | — |
| mixed/no4/tiered/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/tiered/trim | fill | AR/fill | 0 | — | — | -4.833 | -7 | 10 | 10 | 11/30/Q22 | 29/44/Q11 | 15/30/Q24 | Q8,Q6,Q0,Q10,Q15,Q12,Q16,Q27,Q18,Q32 |
| mixed/no4/tiered/trim | cap1 | AR/cap1 | -2 | — | Q4,Q21 | 301.611 | 551 | 599 | 599 | 34/554/Q32 | 36/575/Q32 | 36/599/Q32 | — |
| mixed/no4/tiered/trim | cap2 | AR/cap2 | -4 | — | Q4,Q9,Q21,Q25 | 138.111 | 253 | 251 | 251 | 32/221/Q12 | 36/240/Q12 | 36/253/Q12,Q16 | — |
| mixed/no4/tiered/trim | cap3 | AR/cap3 | 0 | — | — | -118.917 | -201 | -171 | -171 | 0 | 7/23/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | Q25 |
| mixed/no4/tiered/trim | split | AR/split | -2 | — | Q4,Q21 | 129.278 | 197 | 205 | 205 | 28/149/Q12 | 34/184/Q12 | 36/205/Q32 | Q3,Q23 |
| mixed/no4/tiered/trim | split_guard | AR/split_guard | 0 | — | — | 5.389 | 2 | 24 | 24 | 16/49/Q22 | 34/56/Q22 | 21/54/Q24 | Q3,Q9,Q0,Q10,Q16,Q23,Q25,Q27,Q19,Q18,Q29,Q31,Q35 |
| mixed/no4/tiered/trim | first_only | AR/first_only | -4 | — | Q4,Q9,Q21,Q25 | 129.944 | 197 | 213 | 213 | 28/149/Q12 | 36/184/Q12 | 36/213/Q32 | Q3,Q9,Q8,Q25 |
| mixed/no4/tiered/trim | deadline | AR/deadline | -4 | — | Q4,Q9,Q21,Q25 | 129.694 | 227 | 249 | 249 | 28/204/Q32 | 36/225/Q32 | 36/249/Q32 | Q3,Q9,Q8,Q25 |
| mixed/no4/tiered/efficiency | deadline | cap1优 | 0 | Q9,Q25 | Q4,Q21 | -134.611 | -239 | -258 | -258 | 0 | 2/12/Q4,Q21 | 4/24/Q21 | — |
| mixed/no4/tiered/efficiency | deadline | cap2 | 2 | Q9,Q25 | — | -35.667 | -49 | -36 | -36 | 0 | 0 | 4/24/Q5 | — |
| mixed/no4/tiered/efficiency | deadline | cap3 | 2 | Q9,Q25 | — | 32.722 | 72 | 86 | 86 | 27/96/Q34,Q32 | 27/96/Q34,Q32 | 28/86/Q32 | — |
| mixed/no4/tiered/efficiency | deadline | fill优快 | 0 | — | — | 35 | 90 | 108 | 108 | 28/144/Q30 | 28/144/Q30 | 25/120/Q30 | — |
| mixed/no4/tiered/efficiency | deadline | split | 0 | — | — | 34.944 | 88 | 108 | 108 | 28/144/Q30 | 28/144/Q30 | 25/120/Q30 | — |
| mixed/no4/tiered/efficiency | deadline | split_guard | 0 | — | — | 34.944 | 88 | 108 | 108 | 28/144/Q30 | 28/144/Q30 | 25/120/Q30 | — |
| mixed/no4/tiered/efficiency | deadline | first_only | 0 | — | — | 27.611 | 76 | 108 | 108 | 22/120/Q34,Q30,Q32 | 22/120/Q34,Q30,Q32 | 20/108/Q32 | — |
| mixed/no4/tiered/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| mixed/no4/tiered/efficiency | fill | AR/fill | 0 | — | — | -78.722 | -121 | -112 | -112 | 0 | 8/7/Q4,Q5,Q3,Q9,Q21,Q26,Q23,Q25 | 0 | — |
| mixed/no4/tiered/efficiency | cap1 | AR/cap1 | 0 | — | — | 201.889 | 362 | 393 | 393 | 34/362/Q32 | 36/371/Q32 | 36/393/Q32 | — |
| mixed/no4/tiered/efficiency | cap2 | AR/cap2 | -4 | — | Q4,Q9,Q21,Q25 | 126.056 | 222 | 227 | 227 | 32/204/Q16 | 36/223/Q16 | 36/227/Q16,Q32 | — |
| mixed/no4/tiered/efficiency | cap3 | AR/cap3 | 0 | — | — | -158.917 | -255 | -245 | -245 | 0 | 6/7/Q4,Q5,Q3,Q21,Q26,Q23 | 0 | — |
| mixed/no4/tiered/efficiency | split | AR/split | -2 | — | Q4,Q21 | 55.444 | 85 | 83 | 83 | 24/60/Q16 | 32/79/Q16 | 36/98/Q33 | Q2,Q24,Q22 |
| mixed/no4/tiered/efficiency | split_guard | AR/split_guard | 0 | — | — | -68.444 | -110 | -98 | -98 | 0 | 9/19/Q4,Q5,Q21,Q26 | 0 | Q3,Q9,Q8,Q23,Q25 |
| mixed/no4/tiered/efficiency | first_only | AR/first_only | -2 | — | Q4,Q21 | 62.778 | 97 | 83 | 83 | 26/72/Q16 | 35/91/Q16 | 36/110/Q33 | Q3,Q9,Q8,Q24 |
| mixed/no4/tiered/efficiency | deadline | AR/deadline | -2 | — | Q4,Q21 | 90.639 | 171 | 189 | 189 | 27/158/Q30 | 35/177/Q30,Q32 | 36/189/Q32 | Q3,Q9,Q8,Q24 |
| cost/bins/wide/ar_single | deadline | cap1优 | 0 | — | — | 0 | -1 | -1 | -1 | 0 | 1/2/A | 1/2/A | — |
| cost/bins/wide/ar_single | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/ar_single | deadline | cap3优 | 0 | — | — | -3 | -1 | -1 | -1 | 1/5/C | 0 | 0 | — |
| cost/bins/wide/ar_single | deadline | fill优 | 0 | — | — | -3 | -1 | -1 | -1 | 1/5/C | 0 | 0 | — |
| cost/bins/wide/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | deadline | cap1优 | 0 | — | — | -4 | -14 | -14 | -14 | 0 | 1/6/A | 1/6/A | — |
| cost/bins/wide/trim | deadline | cap2优 | 0 | — | — | 0.667 | -6 | -6 | -6 | 0 | 2/4/A,B | 2/4/A,B | — |
| cost/bins/wide/trim | deadline | cap3优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/trim | fill | AR/fill | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/bins/wide/trim | cap1 | AR/cap1 | 0 | — | — | 14 | 21 | 21 | 21 | 2/14/C | 3/21/C | 3/21/C | — |
| cost/bins/wide/trim | cap2 | AR/cap2 | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/bins/wide/trim | cap3 | AR/cap3 | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/bins/wide/trim | split | AR/split | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/trim | split_guard | AR/split_guard | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/trim | first_only | AR/first_only | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/trim | deadline | AR/deadline | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/efficiency | deadline | cap1优 | 0 | — | — | -4 | -14 | -14 | -14 | 0 | 1/6/A | 1/6/A | — |
| cost/bins/wide/efficiency | deadline | cap2优 | 0 | — | — | 0.667 | -6 | -6 | -6 | 0 | 2/4/A,B | 2/4/A,B | — |
| cost/bins/wide/efficiency | deadline | cap3优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | deadline | fill优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/bins/wide/efficiency | fill | AR/fill | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/bins/wide/efficiency | cap1 | AR/cap1 | 0 | — | — | 14 | 21 | 21 | 21 | 2/14/C | 3/21/C | 3/21/C | — |
| cost/bins/wide/efficiency | cap2 | AR/cap2 | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/bins/wide/efficiency | cap3 | AR/cap3 | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/bins/wide/efficiency | split | AR/split | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/efficiency | split_guard | AR/split_guard | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/efficiency | first_only | AR/first_only | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/bins/wide/efficiency | deadline | AR/deadline | 0 | — | — | 10 | 8 | 8 | 8 | 0 | 3/11/A,B | 3/11/A,B | C |
| cost/no4/wide/ar_single | deadline | cap1优 | 0 | — | — | 0 | -1 | -1 | -1 | 0 | 1/2/A | 1/2/A | — |
| cost/no4/wide/ar_single | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/ar_single | deadline | cap3优 | 0 | — | — | -11 | -9 | -9 | -9 | 1/5/C | 0 | 0 | — |
| cost/no4/wide/ar_single | deadline | fill优 | 0 | — | — | -11 | -9 | -9 | -9 | 1/5/C | 0 | 0 | — |
| cost/no4/wide/ar_single | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/ar_single | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/ar_single | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/ar_single | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | deadline | cap1优 | 0 | — | — | -4.667 | -8 | -8 | -8 | 0 | 1/2/A | 1/2/A | — |
| cost/no4/wide/trim | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | deadline | cap3优 | 0 | — | — | -8.667 | -2 | -2 | -2 | 1/12/C | 0 | 0 | — |
| cost/no4/wide/trim | deadline | fill优 | 0 | — | — | -8.667 | -2 | -2 | -2 | 1/12/C | 0 | 0 | — |
| cost/no4/wide/trim | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/trim | fill | AR/fill | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/no4/wide/trim | cap1 | AR/cap1 | 0 | — | — | 14 | 21 | 21 | 21 | 2/14/C | 3/21/C | 3/21/C | — |
| cost/no4/wide/trim | cap2 | AR/cap2 | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/trim | cap3 | AR/cap3 | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/no4/wide/trim | split | AR/split | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/trim | split_guard | AR/split_guard | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/trim | first_only | AR/first_only | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/trim | deadline | AR/deadline | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/efficiency | deadline | cap1优 | 0 | — | — | -4.667 | -8 | -8 | -8 | 0 | 1/2/A | 1/2/A | — |
| cost/no4/wide/efficiency | deadline | cap2优快 | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/efficiency | deadline | cap3优 | 0 | — | — | -8.667 | -2 | -2 | -2 | 1/12/C | 0 | 0 | — |
| cost/no4/wide/efficiency | deadline | fill优 | 0 | — | — | -8.667 | -2 | -2 | -2 | 1/12/C | 0 | 0 | — |
| cost/no4/wide/efficiency | deadline | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/efficiency | deadline | split_guard | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/efficiency | deadline | first_only | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/efficiency | split_guard | split | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| cost/no4/wide/efficiency | fill | AR/fill | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/no4/wide/efficiency | cap1 | AR/cap1 | 0 | — | — | 14 | 21 | 21 | 21 | 2/14/C | 3/21/C | 3/21/C | — |
| cost/no4/wide/efficiency | cap2 | AR/cap2 | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/efficiency | cap3 | AR/cap3 | 0 | — | — | 7 | 7 | 7 | 7 | 0 | 3/7/A,B,C | 3/7/A,B,C | — |
| cost/no4/wide/efficiency | split | AR/split | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/efficiency | split_guard | AR/split_guard | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/efficiency | first_only | AR/first_only | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
| cost/no4/wide/efficiency | deadline | AR/deadline | 0 | — | — | 9.333 | 14 | 14 | 14 | 1/7/C | 3/14/C | 3/14/C | — |
