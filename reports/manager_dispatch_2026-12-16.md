# IC Design Agent - Daily Manager Dispatch

- Date: 2026-12-16
- Tasks selected: 5

## P02 - Load transient overshoot root-cause

- Project: PMI
- Domain: PMIC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 比較 load step、slew rate、Cout/ESR 與 control response。
- Acceptance: 提供 ΔV、settling time、peak current、測試條件與改善前後比較。

## A02 - Input-referred noise budget

- Project: ANA
- Domain: Analog IC
- Priority: 2
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 拆解 input pair、load、bias branch 的 noise contribution。
- Acceptance: 提供 integrated noise、頻帶、noise density 與各支路貢獻表。

## A03 - CMFB startup 與 common-mode settling

- Project: ANA
- Domain: Analog IC
- Priority: 2
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 確認 CMFB loop 啟動與輸出共模收斂。
- Acceptance: 提交 startup transient、settling time、common-mode target 與 overshoot。

## A01 - OTA compensation 與 Phase Margin corner review

- Project: ANA
- Domain: Analog IC
- Priority: 1
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 檢查 Miller compensation、零點位置與負載條件對 loop stability 的影響。
- Acceptance: 提交 TT/SS/FF、VDD min/nom/max、Cload min/max 的 PM/UGB 表；所有 corner 達專案假設門檻。

## R03 - PLL phase-noise budget

- Project: RF
- Domain: RFIC
- Priority: 2
- Simulation enabled: False
- Simulation mode: SINGLE
- Objective: 拆分 reference、PFD/CP、loop filter、VCO、divider noise。
- Acceptance: 提交 phase-noise offset table、integrated jitter 與 reference condition。
