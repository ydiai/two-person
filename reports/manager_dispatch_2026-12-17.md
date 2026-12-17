# IC Design Agent - Daily Manager Dispatch

- Date: 2026-12-17
- Tasks selected: 5

## R01 - LNA input matching and noise review

- Project: RF
- Domain: RFIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 檢查 matching network、gain、NF 與穩定度的取捨。
- Acceptance: 提供 S11、gain、NF、stability factor 與 PVT 對照。

## R02 - PA linearity and load-pull correlation

- Project: RF
- Domain: RFIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 檢查 P1dB、IIP3/ACLR、效率與 load-pull optimum。
- Acceptance: 列出輸出功率、PAE、線性度、load impedance 與 thermal condition。

## D01 - CDC synchronizer exception closure

- Project: DIG
- Domain: Digital IC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 逐條檢查跨時脈路徑、同步器結構與 waiver 合理性。
- Acceptance: 每條 waiver 有 source/destination clock、同步器證據、owner、reviewer 與 rationale。

## D03 - RTL lint 與 reset sequencing

- Project: DIG
- Domain: Digital IC
- Priority: 2
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 清除高優先級 lint 並確認 reset release 行為。
- Acceptance: lint 0 critical；reset assertion 與基本 regression 通過。

## D02 - STA setup/hold path triage

- Project: DIG
- Domain: Digital IC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 分類最差 setup/hold path 並提出可執行修正。
- Acceptance: 列出 startpoint/endpoint、slack、path group、cell/net delay、修正責任人。
