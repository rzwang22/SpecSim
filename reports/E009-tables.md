# E009　逐组实测表

由 [report.py](../experiments/E009/report.py) 读取[正式归档](../results/E009/)生成。仅含 CPU 合成仿真。时延为虚拟 µs，面积为请求·µs。均值显示至两位，完整精度见 CSV。

## 计数

C2 的主例 Trim 只追加 11 场。反序、强制和兼容探针单列。

| 来源 | 流数 | 条件数 | 场次 | 完整 | 事件 | 物理工作 | 决策 | 动作报价 |
|---|---|---|---|---|---|---|---|---|
| C1 | 15 | 45 | 1485 | 1485 | 187450 | 8958 | 5702 | 2228 |
| C2 | 60 | 60 | 1320 | 1320 | 179993 | 7259 | 4853 | 2768 |
| C2补充 | 1 | 1 | 11 | 11 | 2125 | 96 | 48 | 28 |
| C3 | 2 | 2 | 66 | 66 | 8536 | 352 | 212 | 130 |
| C4 | 1 | 1 | 33 | 33 | 8196 | 431 | 259 | 74 |
| C5 | 1 | 1 | 36 | 36 | 80956 | 5715 | 1896 | 828 |

## 物理工作与费用

各项累计于该组实际执行的全部试验，仅作账本核验。H 为填充行，填充费已含在 V 中。

| 组 | D次 | X次 | V次 | Y次 | D忙 | X忙 | V忙 | Y忙 | H | 填充费 | 回退费 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | 3256 | 0 | 5702 | 0 | 6512 | 0 | 41789 | 0 | 2193 | 4386 | 21 |
| C2 | 2454 | 0 | 4901 | 0 | 4908 | 0 | 37143 | 0 | 2228 | 4456 | 0 |
| C3 | 140 | 0 | 212 | 0 | 280 | 0 | 1858 | 0 | 148 | 296 | 0 |
| C4 | 172 | 0 | 259 | 0 | 344 | 0 | 2147 | 0 | 119 | 238 | 0 |
| C5 | 1273 | 1273 | 1896 | 1273 | 2546 | 2546 | 25356 | 3819 | 3023 | 6046 | 0 |

## 主例排空与时延

按冻结配置分别汇报。C1 展示 11 和 12，C2 展示 5/8/12，C5 展示全部模式。推迟时间按人累加。最近秩 P95 在小样本中等于最大值。
### C1

| 流 | 费率 | 模式 | 接纳 | 排空 | 响应均值 | P95 | 最大响应 | TTFT均值 | 最大TTFT | 最大等待 | 推迟次数 | 推迟时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| n7t11 | base | ar_single | fill | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | base | ar_single | split | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | base | ar_single | split_guard | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | base | efficiency | fill | 46 | 37.44 | 46 | 46 | 29.67 | 35 | 0 | 0 | 0 |
| n7t11 | base | efficiency | split | 35 | 22 | 30 | 30 | 17.78 | 24 | 19 | 1 | 19 |
| n7t11 | base | efficiency | split_guard | 35 | 22 | 30 | 30 | 17.78 | 24 | 19 | 1 | 19 |
| n7t11 | base | trim | fill | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | base | trim | split | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | base | trim | split_guard | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | nine | ar_single | fill | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | nine | ar_single | split | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | nine | ar_single | split_guard | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | nine | efficiency | fill | 32 | 23.44 | 32 | 32 | 18.78 | 21 | 0 | 0 | 0 |
| n7t11 | nine | efficiency | split | 32 | 23.44 | 32 | 32 | 18.78 | 21 | 0 | 0 | 0 |
| n7t11 | nine | efficiency | split_guard | 32 | 23.44 | 32 | 32 | 18.78 | 21 | 0 | 0 | 0 |
| n7t11 | nine | trim | fill | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | nine | trim | split | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | nine | trim | split_guard | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | small | ar_single | fill | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | small | ar_single | split | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | small | ar_single | split_guard | 32 | 19.67 | 21 | 21 | 17.44 | 21 | 4 | 0 | 0 |
| n7t11 | small | efficiency | fill | 35 | 26.44 | 35 | 35 | 21.11 | 24 | 0 | 0 | 0 |
| n7t11 | small | efficiency | split | 35 | 26.44 | 35 | 35 | 21.11 | 24 | 0 | 0 | 0 |
| n7t11 | small | efficiency | split_guard | 35 | 26.44 | 35 | 35 | 21.11 | 24 | 0 | 0 | 0 |
| n7t11 | small | trim | fill | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | small | trim | split | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t11 | small | trim | split_guard | 38 | 25.22 | 27 | 27 | 25.22 | 27 | 8 | 0 | 0 |
| n7t12 | base | ar_single | fill | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | base | ar_single | split | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | base | ar_single | split_guard | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | base | efficiency | fill | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | base | efficiency | split | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | base | efficiency | split_guard | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | base | trim | fill | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | base | trim | split | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | base | trim | split_guard | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | nine | ar_single | fill | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | nine | ar_single | split | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | nine | ar_single | split_guard | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | nine | efficiency | fill | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | nine | efficiency | split | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | nine | efficiency | split_guard | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | nine | trim | fill | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | nine | trim | split | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | nine | trim | split_guard | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | small | ar_single | fill | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | small | ar_single | split | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | small | ar_single | split_guard | 32 | 18.89 | 20 | 20 | 16.67 | 20 | 3 | 0 | 0 |
| n7t12 | small | efficiency | fill | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | small | efficiency | split | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | small | efficiency | split_guard | 37 | 23.44 | 25 | 25 | 21.89 | 25 | 6 | 0 | 0 |
| n7t12 | small | trim | fill | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | small | trim | split | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |
| n7t12 | small | trim | split_guard | 38 | 24.44 | 26 | 26 | 24.44 | 26 | 7 | 0 | 0 |

### C2

| 流 | 费率 | 模式 | 接纳 | 排空 | 响应均值 | P95 | 最大响应 | TTFT均值 | 最大TTFT | 最大等待 | 推迟次数 | 推迟时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| wave-5-8-12 | base | ar_single | fill | 34 | 20.08 | 22 | 22 | 20.08 | 22 | 5 | 0 | 0 |
| wave-5-8-12 | base | ar_single | split | 29 | 14.15 | 17 | 17 | 14.15 | 17 | 9 | 1 | 9 |
| wave-5-8-12 | base | ar_single | split_guard | 29 | 14.15 | 17 | 17 | 14.15 | 17 | 9 | 1 | 9 |
| wave-5-8-12 | base | efficiency | fill | 38 | 23.31 | 26 | 26 | 23.31 | 26 | 7 | 0 | 0 |
| wave-5-8-12 | base | efficiency | split | 35 | 18.77 | 23 | 23 | 18.77 | 23 | 11 | 1 | 11 |
| wave-5-8-12 | base | efficiency | split_guard | 35 | 18.77 | 23 | 23 | 18.77 | 23 | 11 | 1 | 11 |
| wave-5-8-12 | base | trim | fill | 38 | 23.31 | 26 | 26 | 23.31 | 26 | 7 | 0 | 0 |
| wave-5-8-12 | base | trim | split | 35 | 18.77 | 23 | 23 | 18.77 | 23 | 11 | 1 | 11 |
| wave-5-8-12 | base | trim | split_guard | 35 | 18.77 | 23 | 23 | 18.77 | 23 | 11 | 1 | 11 |

### C3

| 流 | 费率 | 模式 | 接纳 | 排空 | 响应均值 | P95 | 最大响应 | TTFT均值 | 最大TTFT | 最大等待 | 推迟次数 | 推迟时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tree-ab | base | ar_single | fill | 36 | 33.33 | 36 | 36 | 33 | 33 | 0 | 0 | 0 |
| tree-ab | base | ar_single | split | 22 | 18.11 | 22 | 22 | 17.56 | 22 | 17 | 1 | 17 |
| tree-ab | base | ar_single | split_guard | 22 | 18.11 | 22 | 22 | 17.56 | 22 | 17 | 1 | 17 |
| tree-ab | base | efficiency | fill | 40 | 35.56 | 40 | 40 | 35 | 35 | 0 | 0 | 0 |
| tree-ab | base | efficiency | split | 26 | 20.56 | 26 | 26 | 19.78 | 26 | 19 | 1 | 19 |
| tree-ab | base | efficiency | split_guard | 26 | 20.56 | 26 | 26 | 19.78 | 26 | 19 | 1 | 19 |
| tree-ab | base | trim | fill | 40 | 35.56 | 40 | 40 | 35 | 35 | 0 | 0 | 0 |
| tree-ab | base | trim | split | 40 | 35.56 | 40 | 40 | 35.56 | 40 | 35 | 1 | 35 |
| tree-ab | base | trim | split_guard | 40 | 35.56 | 40 | 40 | 35.56 | 40 | 35 | 1 | 35 |
| tree-xb | base | ar_single | fill | 36 | 33.33 | 36 | 36 | 33 | 33 | 0 | 0 | 0 |
| tree-xb | base | ar_single | split | 22 | 18.11 | 22 | 22 | 17.56 | 22 | 17 | 1 | 17 |
| tree-xb | base | ar_single | split_guard | 22 | 18.11 | 22 | 22 | 17.56 | 22 | 17 | 1 | 17 |
| tree-xb | base | efficiency | fill | 40 | 35.56 | 40 | 40 | 35 | 35 | 0 | 0 | 0 |
| tree-xb | base | efficiency | split | 26 | 20.56 | 26 | 26 | 19.78 | 26 | 19 | 1 | 19 |
| tree-xb | base | efficiency | split_guard | 26 | 20.56 | 26 | 26 | 19.78 | 26 | 19 | 1 | 19 |
| tree-xb | base | trim | fill | 40 | 35.56 | 40 | 40 | 35 | 35 | 0 | 0 | 0 |
| tree-xb | base | trim | split | 42 | 36.56 | 42 | 42 | 35.78 | 42 | 35 | 1 | 35 |
| tree-xb | base | trim | split_guard | 42 | 36.56 | 42 | 42 | 35.78 | 42 | 35 | 1 | 35 |

### C4

| 流 | 费率 | 模式 | 接纳 | 排空 | 响应均值 | P95 | 最大响应 | TTFT均值 | 最大TTFT | 最大等待 | 推迟次数 | 推迟时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| long | base | ar_single | fill | 67 | 64.89 | 67 | 67 | 20.44 | 48 | 15 | 0 | 0 |
| long | base | ar_single | split | 54 | 49.22 | 51 | 51 | 19 | 35 | 32 | 1 | 17 |
| long | base | ar_single | split_guard | 54 | 49.22 | 51 | 51 | 19 | 35 | 32 | 1 | 17 |
| long | base | efficiency | fill | 73 | 68.78 | 73 | 73 | 20.78 | 35 | 0 | 0 | 0 |
| long | base | efficiency | split | 62 | 55.44 | 57 | 57 | 21.67 | 43 | 38 | 2 | 38 |
| long | base | efficiency | split_guard | 73 | 70.89 | 73 | 73 | 22.89 | 54 | 19 | 1 | 19 |
| long | base | trim | fill | 73 | 68.78 | 73 | 73 | 20.78 | 35 | 0 | 0 | 0 |
| long | base | trim | split | 62 | 55.44 | 57 | 57 | 21.67 | 43 | 38 | 2 | 38 |
| long | base | trim | split_guard | 73 | 70.89 | 73 | 73 | 22.89 | 54 | 19 | 1 | 19 |

### C5

| 流 | 费率 | 模式 | 接纳 | 排空 | 响应均值 | P95 | 最大响应 | TTFT均值 | 最大TTFT | 最大等待 | 推迟次数 | 推迟时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mixed | bins | ar_single | fill | 5272 | 148.14 | 231 | 237 | 102.39 | 199 | 190 | 0 | 0 |
| mixed | bins | ar_single | split | 5272 | 148.14 | 231 | 237 | 102.39 | 199 | 190 | 0 | 0 |
| mixed | bins | ar_single | split_guard | 5272 | 148.14 | 231 | 237 | 102.39 | 199 | 190 | 0 | 0 |
| mixed | bins | round_robin | fill | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | round_robin | split | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | round_robin | split_guard | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | global | fill | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | global | split | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | global | split_guard | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | progress | fill | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | progress | split | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | progress | split_guard | 5532 | 297.14 | 472 | 497 | 230.14 | 445 | 405 | 0 | 0 |
| mixed | bins | trim | fill | 5498 | 280.19 | 448 | 463 | 217.25 | 413 | 373 | 0 | 0 |
| mixed | bins | trim | split | 5498 | 280.19 | 448 | 463 | 217.25 | 413 | 373 | 0 | 0 |
| mixed | bins | trim | split_guard | 5498 | 280.19 | 448 | 463 | 217.25 | 413 | 373 | 0 | 0 |
| mixed | bins | efficiency | fill | 5378 | 206.25 | 331 | 343 | 155.25 | 301 | 277 | 0 | 0 |
| mixed | bins | efficiency | split | 5378 | 206.25 | 331 | 343 | 155.25 | 301 | 277 | 0 | 0 |
| mixed | bins | efficiency | split_guard | 5378 | 206.25 | 331 | 343 | 155.25 | 301 | 277 | 0 | 0 |

## 整场固定上限与逐流固定上限

每行在同一来源、验证费率、模式和预算内求和。最优 c 在整行固定。右两列分别对每条流事后选择全程最优固定上限，计数顺序为动态快/平/慢。

| 来源 | 费率 | 模式 | N | 最优c | 固定总排空 | fill | split | guard | split对逐流 | guard对逐流 |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | base | ar_single | 15 | [4] | 425 | 444 | 418 | 418 | 0/15/0 | 0/15/0 |
| C1 | base | efficiency | 15 | [8] | 474 | 496 | 471 | 471 | 0/15/0 | 0/15/0 |
| C1 | base | trim | 15 | [7,8,9] | 503 | 503 | 498 | 498 | 0/15/0 | 0/15/0 |
| C1 | nine | ar_single | 15 | [4] | 425 | 430 | 417 | 417 | 0/15/0 | 0/15/0 |
| C1 | nine | efficiency | 15 | [9] | 468 | 468 | 465 | 465 | 0/15/0 | 0/15/0 |
| C1 | nine | trim | 15 | [7,8,9] | 503 | 503 | 498 | 498 | 0/15/0 | 0/15/0 |
| C1 | small | ar_single | 15 | [4] | 425 | 433 | 418 | 418 | 0/15/0 | 0/15/0 |
| C1 | small | efficiency | 15 | [8,9] | 474 | 474 | 471 | 471 | 0/15/0 | 0/15/0 |
| C1 | small | trim | 15 | [7,8,9] | 503 | 503 | 498 | 498 | 0/15/0 | 0/15/0 |
| C2 | base | ar_single | 60 | [4] | 1593 | 1739 | 1561 | 1561 | 12/48/0 | 12/48/0 |
| C2 | base | efficiency | 60 | [4] | 1912 | 1934 | 1804 | 1804 | 15/45/0 | 15/45/0 |
| C2 | base | trim | 1 | [4,8,9] | 38 | 38 | 35 | 35 | 1/0/0 | 1/0/0 |
| C3 | base | ar_single | 2 | [8] | 44 | 72 | 44 | 44 | 0/2/0 | 0/2/0 |
| C3 | base | efficiency | 2 | [8] | 52 | 80 | 52 | 52 | 0/2/0 | 0/2/0 |
| C3 | base | trim | 2 | [7] | 56 | 80 | 82 | 82 | 0/0/2 | 0/0/2 |
| C4 | base | ar_single | 1 | [8] | 54 | 67 | 54 | 54 | 0/1/0 | 0/1/0 |
| C4 | base | efficiency | 1 | [8] | 62 | 73 | 62 | 73 | 0/1/0 | 0/0/1 |
| C4 | base | trim | 1 | [8] | 62 | 73 | 62 | 73 | 0/1/0 | 0/0/1 |
| C5 | bins | ar_single | 1 | [4] | 5272 | 5272 | 5272 | 5272 | 0/1/0 | 0/1/0 |
| C5 | bins | round_robin | 1 | [3] | 5512 | 5532 | 5532 | 5532 | 0/0/1 | 0/0/1 |
| C5 | bins | global | 1 | [3] | 5512 | 5532 | 5532 | 5532 | 0/0/1 | 0/0/1 |
| C5 | bins | progress | 1 | [3] | 5512 | 5532 | 5532 | 5532 | 0/0/1 | 0/0/1 |
| C5 | bins | trim | 1 | [3] | 5464 | 5498 | 5498 | 5498 | 0/0/1 | 0/0/1 |
| C5 | bins | efficiency | 1 | [4] | 5378 | 5378 | 5378 | 5378 | 0/1/0 | 0/1/0 |

## 同流对照

各列分母均为本行 N 个有效配对。快/平/慢按排空，AR 同一试验仅由 ID 引用。F、S、G 分别代表 fill、split、split_guard。左侧为待测，右侧为参照。

| 来源 | 费率 | 模式 | N | S/F | G/F | F/AR-F | S/AR-F | S/AR-S | G/AR-G |
|---|---|---|---|---|---|---|---|---|---|
| C1 | base | ar_single | 15 | 6/9/0 | 6/9/0 | — | — | — | — |
| C1 | base | efficiency | 15 | 5/10/0 | 5/10/0 | 1/0/14 | 2/0/13 | 0/0/15 | 0/0/15 |
| C1 | base | trim | 15 | 5/10/0 | 5/10/0 | 1/0/14 | 1/0/14 | 0/0/15 | 0/0/15 |
| C1 | nine | ar_single | 15 | 5/10/0 | 5/10/0 | — | — | — | — |
| C1 | nine | efficiency | 15 | 3/12/0 | 3/12/0 | 1/1/13 | 1/1/13 | 0/1/14 | 0/1/14 |
| C1 | nine | trim | 15 | 5/10/0 | 5/10/0 | 0/0/15 | 0/0/15 | 0/0/15 | 0/0/15 |
| C1 | small | ar_single | 15 | 6/9/0 | 6/9/0 | — | — | — | — |
| C1 | small | efficiency | 15 | 3/12/0 | 3/12/0 | 1/0/14 | 1/0/14 | 0/0/15 | 0/0/15 |
| C1 | small | trim | 15 | 5/10/0 | 5/10/0 | 0/0/15 | 0/0/15 | 0/0/15 | 0/0/15 |
| C2 | base | ar_single | 60 | 36/24/0 | 36/24/0 | — | — | — | — |
| C2 | base | efficiency | 60 | 36/24/0 | 36/24/0 | 0/0/60 | 15/3/42 | 0/0/60 | 0/0/60 |
| C2 | base | trim | 1 | 1/0/0 | 1/0/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| C3 | base | ar_single | 2 | 2/0/0 | 2/0/0 | — | — | — | — |
| C3 | base | efficiency | 2 | 2/0/0 | 2/0/0 | 0/0/2 | 2/0/0 | 0/0/2 | 0/0/2 |
| C3 | base | trim | 2 | 0/1/1 | 0/1/1 | 0/0/2 | 0/0/2 | 0/0/2 | 0/0/2 |
| C4 | base | ar_single | 1 | 1/0/0 | 1/0/0 | — | — | — | — |
| C4 | base | efficiency | 1 | 1/0/0 | 0/1/0 | 0/0/1 | 1/0/0 | 0/0/1 | 0/0/1 |
| C4 | base | trim | 1 | 1/0/0 | 0/1/0 | 0/0/1 | 1/0/0 | 0/0/1 | 0/0/1 |
| C5 | bins | ar_single | 1 | 0/1/0 | 0/1/0 | — | — | — | — |
| C5 | bins | round_robin | 1 | 0/1/0 | 0/1/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| C5 | bins | global | 1 | 0/1/0 | 0/1/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| C5 | bins | progress | 1 | 0/1/0 | 0/1/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| C5 | bins | trim | 1 | 0/1/0 | 0/1/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |
| C5 | bins | efficiency | 1 | 0/1/0 | 0/1/0 | 0/0/1 | 0/0/1 | 0/0/1 | 0/0/1 |

## 相对 fill 的全部个体时延损失

列出同模式下每个 TTFT 或完整响应变差的请求。差为动态减 fill。其他参照、纯等待变化及未受损者见各组 effects.csv.gz，获益/持平/受损计数和最差者见 pairs.csv.gz。

| 来源 | 流 | 费率 | 模式 | 规则 | 请求 | 等待差 | TTFT差 | 响应差 |
|---|---|---|---|---|---|---|---|---|
| C2 | wave-5-5-10 | base | efficiency | split | R4 | 11 | 3 | 3 |
| C2 | wave-5-5-10 | base | efficiency | split_guard | R4 | 11 | 3 | 3 |
| C2 | wave-5-5-11 | base | efficiency | split | R4 | 11 | 3 | 3 |
| C2 | wave-5-5-11 | base | efficiency | split_guard | R4 | 11 | 3 | 3 |
| C2 | wave-5-8-10 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-5-8-10 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-5-8-11 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-5-8-11 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-6-1-10 | base | efficiency | split | R4 | 11 | 3 | 3 |
| C2 | wave-6-1-10 | base | efficiency | split | R5 | 11 | 3 | 3 |
| C2 | wave-6-1-10 | base | efficiency | split_guard | R4 | 11 | 3 | 3 |
| C2 | wave-6-1-10 | base | efficiency | split_guard | R5 | 11 | 3 | 3 |
| C2 | wave-6-1-11 | base | efficiency | split | R4 | 11 | 3 | 3 |
| C2 | wave-6-1-11 | base | efficiency | split | R5 | 11 | 3 | 3 |
| C2 | wave-6-1-11 | base | efficiency | split_guard | R4 | 11 | 3 | 3 |
| C2 | wave-6-1-11 | base | efficiency | split_guard | R5 | 11 | 3 | 3 |
| C2 | wave-6-5-10 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-6-5-10 | base | efficiency | split | R5 | 11 | 11 | 11 |
| C2 | wave-6-5-10 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-6-5-10 | base | efficiency | split_guard | R5 | 11 | 11 | 11 |
| C2 | wave-6-5-11 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-6-5-11 | base | efficiency | split | R5 | 11 | 11 | 11 |
| C2 | wave-6-5-11 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-6-5-11 | base | efficiency | split_guard | R5 | 11 | 11 | 11 |
| C2 | wave-6-8-10 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-6-8-10 | base | efficiency | split | R5 | 11 | 11 | 11 |
| C2 | wave-6-8-10 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-6-8-10 | base | efficiency | split_guard | R5 | 11 | 11 | 11 |
| C2 | wave-6-8-11 | base | efficiency | split | R4 | 11 | 11 | 11 |
| C2 | wave-6-8-11 | base | efficiency | split | R5 | 11 | 11 | 11 |
| C2 | wave-6-8-11 | base | efficiency | split_guard | R4 | 11 | 11 | 11 |
| C2 | wave-6-8-11 | base | efficiency | split_guard | R5 | 11 | 11 | 11 |
| C3 | tree-ab | base | trim | split | L7 | 35 | 5 | 5 |
| C3 | tree-ab | base | trim | split_guard | L7 | 35 | 5 | 5 |
| C3 | tree-xb | base | trim | split | A | 0 | 0 | 2 |
| C3 | tree-xb | base | trim | split | L7 | 35 | 7 | 7 |
| C3 | tree-xb | base | trim | split_guard | A | 0 | 0 | 2 |
| C3 | tree-xb | base | trim | split_guard | L7 | 35 | 7 | 7 |
| C4 | long | base | efficiency | split | L | 38 | 8 | 8 |
| C4 | long | base | efficiency | split_guard | L | 19 | 19 | 19 |
| C4 | long | base | trim | split | L | 38 | 8 | 8 |
| C4 | long | base | trim | split_guard | L | 19 | 19 | 19 |

## C1 各流的三档费率

每格为 fill / split / 最佳固定排空，按流保留三次费率测量。

| 流 | 费率 | 模式 | fill | split | 最佳固定 | 并列c |
|---|---|---|---|---|---|---|
| n1t10 | base | ar_single | 19 | 18 | 18 | [2] |
| n1t10 | base | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t10 | base | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t10 | nine | ar_single | 19 | 18 | 18 | [2] |
| n1t10 | nine | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t10 | nine | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t10 | small | ar_single | 19 | 18 | 18 | [2] |
| n1t10 | small | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t10 | small | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t11 | base | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t11 | base | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t11 | base | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t11 | nine | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t11 | nine | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t11 | nine | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t11 | small | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t11 | small | efficiency | 22 | 22 | 22 | [3,4,5,6,7,8,9] |
| n1t11 | small | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t12 | base | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t12 | base | efficiency | 23 | 23 | 23 | [2,3,4,5,6,7,8,9] |
| n1t12 | base | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t12 | nine | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t12 | nine | efficiency | 23 | 23 | 23 | [2,3,4,5,6,7,8,9] |
| n1t12 | nine | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t12 | small | ar_single | 18 | 18 | 18 | [2,3,4,5,6,7,8,9] |
| n1t12 | small | efficiency | 23 | 23 | 23 | [2,3,4,5,6,7,8,9] |
| n1t12 | small | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | base | ar_single | 22 | 22 | 22 | [1,2,3,4,5,6,7,8,9] |
| n1t19 | base | efficiency | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | base | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | nine | ar_single | 22 | 22 | 22 | [1,2,3,4,5,6,7,8,9] |
| n1t19 | nine | efficiency | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | nine | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | small | ar_single | 22 | 22 | 22 | [1,2,3,4,5,6,7,8,9] |
| n1t19 | small | efficiency | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t19 | small | trim | 24 | 24 | 24 | [2,3,4,5,6,7,8,9] |
| n1t20 | base | ar_single | 23 | 23 | 23 | [1,2,3,4,5,6,7,8,9] |
| n1t20 | base | efficiency | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n1t20 | base | trim | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n1t20 | nine | ar_single | 23 | 23 | 23 | [1,2,3,4,5,6,7,8,9] |
| n1t20 | nine | efficiency | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n1t20 | nine | trim | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n1t20 | small | ar_single | 23 | 23 | 23 | [1,2,3,4,5,6,7,8,9] |
| n1t20 | small | efficiency | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n1t20 | small | trim | 25 | 25 | 25 | [2,3,4,5,6,7,8,9] |
| n6t10 | base | ar_single | 27 | 27 | 27 | [8,9] |
| n6t10 | base | efficiency | 30 | 30 | 30 | [8,9] |
| n6t10 | base | trim | 38 | 37 | 37 | [4] |
| n6t10 | nine | ar_single | 27 | 27 | 27 | [8,9] |
| n6t10 | nine | efficiency | 30 | 30 | 30 | [8,9] |
| n6t10 | nine | trim | 38 | 37 | 37 | [4] |
| n6t10 | small | ar_single | 27 | 27 | 27 | [8,9] |
| n6t10 | small | efficiency | 30 | 30 | 30 | [8,9] |
| n6t10 | small | trim | 38 | 37 | 37 | [4] |
| n6t11 | base | ar_single | 32 | 29 | 29 | [4] |
| n6t11 | base | efficiency | 30 | 30 | 30 | [8,9] |
| n6t11 | base | trim | 38 | 37 | 37 | [4] |
| n6t11 | nine | ar_single | 32 | 29 | 29 | [4] |
| n6t11 | nine | efficiency | 30 | 30 | 30 | [8,9] |
| n6t11 | nine | trim | 38 | 37 | 37 | [4] |
| n6t11 | small | ar_single | 32 | 29 | 29 | [4] |
| n6t11 | small | efficiency | 30 | 30 | 30 | [8,9] |
| n6t11 | small | trim | 38 | 37 | 37 | [4] |
| n6t12 | base | ar_single | 32 | 29 | 29 | [4] |
| n6t12 | base | efficiency | 37 | 36 | 36 | [4] |
| n6t12 | base | trim | 38 | 37 | 37 | [4] |
| n6t12 | nine | ar_single | 32 | 29 | 29 | [4] |
| n6t12 | nine | efficiency | 37 | 36 | 36 | [4] |
| n6t12 | nine | trim | 38 | 37 | 37 | [4] |
| n6t12 | small | ar_single | 32 | 29 | 29 | [4] |
| n6t12 | small | efficiency | 37 | 36 | 36 | [4] |
| n6t12 | small | trim | 38 | 37 | 37 | [4] |
| n6t19 | base | ar_single | 36 | 33 | 33 | [4] |
| n6t19 | base | efficiency | 38 | 37 | 37 | [4] |
| n6t19 | base | trim | 38 | 37 | 37 | [4] |
| n6t19 | nine | ar_single | 36 | 33 | 33 | [4] |
| n6t19 | nine | efficiency | 38 | 37 | 37 | [4] |
| n6t19 | nine | trim | 38 | 37 | 37 | [4] |
| n6t19 | small | ar_single | 36 | 33 | 33 | [4] |
| n6t19 | small | efficiency | 38 | 37 | 37 | [4] |
| n6t19 | small | trim | 38 | 37 | 37 | [4] |
| n6t20 | base | ar_single | 37 | 34 | 34 | [4] |
| n6t20 | base | efficiency | 39 | 38 | 38 | [4] |
| n6t20 | base | trim | 39 | 38 | 38 | [4] |
| n6t20 | nine | ar_single | 37 | 34 | 34 | [4] |
| n6t20 | nine | efficiency | 39 | 38 | 38 | [4] |
| n6t20 | nine | trim | 39 | 38 | 38 | [4] |
| n6t20 | small | ar_single | 37 | 34 | 34 | [4] |
| n6t20 | small | efficiency | 39 | 38 | 38 | [4] |
| n6t20 | small | trim | 39 | 38 | 38 | [4] |
| n7t10 | base | ar_single | 43 | 30 | 30 | [8] |
| n7t10 | base | efficiency | 46 | 35 | 35 | [8] |
| n7t10 | base | trim | 38 | 38 | 38 | [7,8,9] |
| n7t10 | nine | ar_single | 29 | 29 | 29 | [9] |
| n7t10 | nine | efficiency | 32 | 32 | 32 | [9] |
| n7t10 | nine | trim | 38 | 38 | 38 | [7,8,9] |
| n7t10 | small | ar_single | 32 | 30 | 30 | [8] |
| n7t10 | small | efficiency | 35 | 35 | 35 | [8,9] |
| n7t10 | small | trim | 38 | 38 | 38 | [7,8,9] |
| n7t11 | base | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t11 | base | efficiency | 46 | 35 | 35 | [8] |
| n7t11 | base | trim | 38 | 38 | 38 | [7,8,9] |
| n7t11 | nine | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t11 | nine | efficiency | 32 | 32 | 32 | [9] |
| n7t11 | nine | trim | 38 | 38 | 38 | [7,8,9] |
| n7t11 | small | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t11 | small | efficiency | 35 | 35 | 35 | [8,9] |
| n7t11 | small | trim | 38 | 38 | 38 | [7,8,9] |
| n7t12 | base | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t12 | base | efficiency | 37 | 37 | 37 | [7,8,9] |
| n7t12 | base | trim | 38 | 38 | 38 | [7,8,9] |
| n7t12 | nine | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t12 | nine | efficiency | 37 | 37 | 37 | [7,8,9] |
| n7t12 | nine | trim | 38 | 38 | 38 | [7,8,9] |
| n7t12 | small | ar_single | 32 | 32 | 32 | [7,8,9] |
| n7t12 | small | efficiency | 37 | 37 | 37 | [7,8,9] |
| n7t12 | small | trim | 38 | 38 | 38 | [7,8,9] |
| n7t19 | base | ar_single | 36 | 36 | 36 | [7,8,9] |
| n7t19 | base | efficiency | 38 | 38 | 38 | [7,8,9] |
| n7t19 | base | trim | 38 | 38 | 38 | [7,8,9] |
| n7t19 | nine | ar_single | 36 | 36 | 36 | [7,8,9] |
| n7t19 | nine | efficiency | 38 | 38 | 38 | [7,8,9] |
| n7t19 | nine | trim | 38 | 38 | 38 | [7,8,9] |
| n7t19 | small | ar_single | 36 | 36 | 36 | [7,8,9] |
| n7t19 | small | efficiency | 38 | 38 | 38 | [7,8,9] |
| n7t19 | small | trim | 38 | 38 | 38 | [7,8,9] |
| n7t20 | base | ar_single | 37 | 37 | 37 | [7,8,9] |
| n7t20 | base | efficiency | 39 | 39 | 39 | [7,8,9] |
| n7t20 | base | trim | 39 | 39 | 39 | [7,8,9] |
| n7t20 | nine | ar_single | 37 | 37 | 37 | [7,8,9] |
| n7t20 | nine | efficiency | 39 | 39 | 39 | [7,8,9] |
| n7t20 | nine | trim | 39 | 39 | 39 | [7,8,9] |
| n7t20 | small | ar_single | 37 | 37 | 37 | [7,8,9] |
| n7t20 | small | efficiency | 39 | 39 | 39 | [7,8,9] |
| n7t20 | small | trim | 39 | 39 | 39 | [7,8,9] |

## C2 的全程最短对照

仅单 token 空树。每个格子为 fill / split / 最佳固定 / 最短排空。完整路径、并列首动作和差值见 anchors.jsonl。

| 流 | AR | Efficiency |
|---|---|---|
| wave-4-1-10 | 13/13/13/13 | 16/16/16/16 |
| wave-4-1-11 | 14/14/14/14 | 16/16/16/16 |
| wave-4-1-12 | 15/15/15/15 | 17/17/17/17 |
| wave-4-1-16 | 19/19/19/19 | 21/21/21/21 |
| wave-4-1-20 | 23/23/23/23 | 25/25/25/25 |
| wave-4-5-10 | 27/22/22/22 | 30/27/27/27 |
| wave-4-5-11 | 28/23/23/23 | 30/27/27/27 |
| wave-4-5-12 | 29/24/24/24 | 31/28/28/28 |
| wave-4-5-16 | 33/28/28/28 | 35/32/32/32 |
| wave-4-5-20 | 37/32/32/32 | 39/36/36/36 |
| wave-4-8-10 | 27/27/27/27 | 30/30/30/30 |
| wave-4-8-11 | 28/28/28/28 | 30/30/30/30 |
| wave-4-8-12 | 29/29/29/29 | 31/31/31/31 |
| wave-4-8-16 | 33/33/33/33 | 35/35/35/35 |
| wave-4-8-20 | 37/37/37/37 | 39/39/39/39 |
| wave-5-1-10 | 20/15/15/15 | 24/18/18/18 |
| wave-5-1-11 | 20/15/15/15 | 24/18/18/18 |
| wave-5-1-12 | 20/15/15/15 | 24/21/21/21 |
| wave-5-1-16 | 20/19/19/19 | 24/21/21/21 |
| wave-5-1-20 | 23/23/23/23 | 25/25/25/25 |
| wave-5-5-10 | 34/24/24/24 | 38/29/29/29 |
| wave-5-5-11 | 34/24/24/24 | 38/29/29/29 |
| wave-5-5-12 | 34/24/24/24 | 38/32/32/31 |
| wave-5-5-16 | 34/28/28/28 | 38/32/32/32 |
| wave-5-5-20 | 37/32/32/32 | 39/36/36/36 |
| wave-5-8-10 | 34/29/30/29 | 38/35/38/35 |
| wave-5-8-11 | 34/29/30/29 | 38/35/38/35 |
| wave-5-8-12 | 34/29/30/29 | 38/35/38/35 |
| wave-5-8-16 | 34/33/34/33 | 38/35/38/35 |
| wave-5-8-20 | 37/37/37/37 | 39/39/39/39 |
| wave-6-1-10 | 20/17/17/17 | 24/22/22/22 |
| wave-6-1-11 | 20/17/17/17 | 24/22/22/22 |
| wave-6-1-12 | 20/17/17/17 | 24/23/23/23 |
| wave-6-1-16 | 20/19/19/19 | 24/23/23/23 |
| wave-6-1-20 | 23/23/23/23 | 25/25/25/25 |
| wave-6-5-10 | 34/26/26/26 | 38/30/33/30 |
| wave-6-5-11 | 34/26/26/26 | 38/30/33/30 |
| wave-6-5-12 | 34/26/26/26 | 38/34/34/31 |
| wave-6-5-16 | 34/28/28/28 | 38/34/34/34 |
| wave-6-5-20 | 37/32/32/32 | 39/36/36/36 |
| wave-6-8-10 | 34/31/32/31 | 38/37/38/37 |
| wave-6-8-11 | 34/31/32/31 | 38/37/38/37 |
| wave-6-8-12 | 34/31/32/31 | 38/37/38/37 |
| wave-6-8-16 | 34/33/34/33 | 38/37/38/37 |
| wave-6-8-20 | 37/37/37/37 | 39/39/39/39 |
| wave-8-1-10 | 20/20/20/20 | 24/24/24/24 |
| wave-8-1-11 | 20/20/20/20 | 24/24/24/24 |
| wave-8-1-12 | 20/20/20/20 | 24/24/24/24 |
| wave-8-1-16 | 20/20/20/20 | 24/24/24/24 |
| wave-8-1-20 | 23/23/23/23 | 25/25/25/25 |
| wave-8-5-10 | 34/29/30/29 | 38/35/38/35 |
| wave-8-5-11 | 34/29/30/29 | 38/35/38/35 |
| wave-8-5-12 | 34/29/30/29 | 38/35/38/35 |
| wave-8-5-16 | 34/29/30/29 | 38/35/38/35 |
| wave-8-5-20 | 37/32/32/32 | 39/36/38/36 |
| wave-8-8-10 | 34/34/34/34 | 38/38/38/38 |
| wave-8-8-11 | 34/34/34/34 | 38/38/38/38 |
| wave-8-8-12 | 34/34/34/34 | 38/38/38/38 |
| wave-8-8-16 | 34/34/34/34 | 38/38/38/38 |
| wave-8-8-20 | 37/37/37/37 | 39/39/39/39 |

## C2 的第二波相位与差距

按第二波与实际同步边界的关系分类。严格落在轮内含 D 接 V 的移交。

| 模式 | 接纳 | N | 同步同刻 | 轮内 | 空闲后 | 达到最短 | 总差距 | 最大差距 |
|---|---|---|---|---|---|---|---|---|
| ar_single | fill | 60 | 0 | 36 | 24 | 24 | 178 | 10 |
| ar_single | split | 60 | 3 | 27 | 30 | 60 | 0 | 0 |
| ar_single | split_guard | 60 | 3 | 27 | 30 | 60 | 0 | 0 |
| efficiency | fill | 60 | 3 | 39 | 18 | 24 | 134 | 9 |
| efficiency | split | 60 | 12 | 30 | 18 | 58 | 4 | 3 |
| efficiency | split_guard | 60 | 12 | 30 | 18 | 58 | 4 | 3 |

## 强制轨迹

逐轮列出冻结人数和实际物理形状。独立于正式策略样本。

| 探针 | 动作 | 冻结 | L | P | 同步 | 物理登记 | 排空 |
|---|---|---|---|---|---|---|---|
| base7 | [2, 7] | [2, 9] | [4, 9] | [4, 16] | [11, 46] | 4 | 46 |
| base6 | [2, 6, 1] | [2, 8, 1] | [4, 8, 1] | [4, 8, 1] | [11, 30, 35] | 6 | 35 |
| nine7 | [2, 7] | [2, 9] | [4, 9] | [4, 9] | [11, 32] | 4 | 32 |
| nine6 | [2, 6, 1] | [2, 8, 1] | [4, 8, 1] | [4, 8, 1] | [11, 30, 35] | 6 | 35 |
| small7 | [2, 7] | [2, 9] | [4, 9] | [4, 9] | [11, 35] | 4 | 35 |
| small6 | [2, 6, 1] | [2, 8, 1] | [4, 8, 1] | [4, 8, 1] | [11, 30, 35] | 6 | 35 |
| ar_single-optimal | [1, 4, 8] | [1, 4, 8] | [1, 4, 8] | [1, 4, 8] | [3, 12, 29] | 3 | 29 |
| ar_single-slow | [5, 8] | [5, 8] | [5, 8] | [8, 8] | [17, 34] | 2 | 34 |
| efficiency-optimal | [1, 4, 8] | [1, 4, 8] | [1, 4, 8] | [1, 4, 8] | [5, 16, 35] | 6 | 35 |
| efficiency-slow | [5, 8] | [5, 8] | [5, 8] | [8, 8] | [19, 38] | 4 | 38 |

强制执行的原始事件和工作登记见 [forced.jsonl.gz](../results/E009/forced.jsonl.gz)。
