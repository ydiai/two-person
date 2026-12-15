# IC Design Agent - Daily Manager Dispatch

- Date: 2026-12-15
- Tasks selected: 5

## C02 - IR drop hotspot correlation

- Project: ASIC
- Domain: ASIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 比對 dynamic/static IR hotspot 與 high-activity region。
- Acceptance: 提供 worst drop、location、power domain、activity source、decap/strap action。

## C03 - Tapeout readiness gate audit

- Project: ASIC
- Domain: ASIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 逐項盤點 STA、DRC、LVS、ERC、antenna、EM/IR、formal、regression。
- Acceptance: 每個 gate 有工具版本、run ID、waiver、owner、reviewer 與狀態。

## C01 - Critical path timing ECO triage

- Project: ASIC
- Domain: ASIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 依 cell delay/net delay 拆解 critical path，提出 ECO 優先序。
- Acceptance: 列出最差 20 條 path、slack、path group、修正策略及 ECO 影響。

## P03 - Efficiency and thermal loss breakdown

- Project: PMI
- Domain: PMIC
- Priority: 2
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 拆分 MOSFET conduction/switching、inductor、driver 與 controller loss。
- Acceptance: 輸入輸出功率、效率、損耗加總與熱假設一致；列出溫度 margin。

## P01 - Buck loop compensation review

- Project: PMI
- Domain: PMIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 檢查 power stage、ESR zero、LC double pole 與補償網路。
- Acceptance: 提交 loop gain、crossover、phase margin、load/corner matrix；不得只用單一典型點。
