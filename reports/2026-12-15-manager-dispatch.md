# Manager Daily Dispatch — 2026-12-15

> 情境模擬資料；非聯發科內部資料。任務與數值為合成內容。

主管派工時間：2026-12-15T09:54+08:00

## 專案健康度

- **Analog Front-End / OTA** (Analog IC)：46% / Deadline `2027-02-12` / Risk GREEN (33.4)
- **Digital SoC Subsystem** (Digital IC)：61% / Deadline `2027-02-05` / Risk GREEN (26.1)
- **Multi-Rail PMIC** (PMIC)：38% / Deadline `2027-01-29` / Risk YELLOW (47.2)
- **Compute ASIC Tapeout** (ASIC)：72% / Deadline `2027-01-09` / Risk RED (68.1)
- **5G RF Transceiver** (RFIC)：51% / Deadline `2027-02-19` / Risk GREEN (28.3)

## 今日派工

### Analog Front-End / OTA — CMFB startup 與 common-mode settling

- Task ID：`20261215-ANA-A03`
- Priority：P2；預估 4 h
- 目標：確認 CMFB loop 啟動與輸出共模收斂。
- 驗收條件：提交 startup transient、settling time、common-mode target 與 overshoot。
- 技術背景：檢查 CMFB loop polarity、補償與輸出負載依賴性。

### Analog Front-End / OTA — OTA compensation 與 Phase Margin corner review

- Task ID：`20261215-ANA-A01`
- Priority：P1；預估 5 h
- 目標：檢查 Miller compensation、零點位置與負載條件對 loop stability 的影響。
- 驗收條件：提交 TT/SS/FF、VDD min/nom/max、Cload min/max 的 PM/UGB 表；所有 corner 達專案假設門檻。
- 技術背景：示範目標：PM ≥ 60°、UGB ≥ 20 MHz；需以實際 testbench 與 PDK 模型驗證。

### Digital SoC Subsystem — CDC synchronizer exception closure

- Task ID：`20261215-DIG-D01`
- Priority：P1；預估 4 h
- 目標：逐條檢查跨時脈路徑、同步器結構與 waiver 合理性。
- 驗收條件：每條 waiver 有 source/destination clock、同步器證據、owner、reviewer 與 rationale。
- 技術背景：檢查 async reset deassertion、reconvergence、pulse crossing、gray-coded pointer。

### Digital SoC Subsystem — STA setup/hold path triage

- Task ID：`20261215-DIG-D02`
- Priority：P1；預估 5 h
- 目標：分類最差 setup/hold path 並提出可執行修正。
- 驗收條件：列出 startpoint/endpoint、slack、path group、cell/net delay、修正責任人。
- 技術背景：示範需檢查 clock uncertainty、latency、OCV 與 constraint coverage。

### Multi-Rail PMIC — Buck loop compensation review

- Task ID：`20261215-PMI-P01`
- Priority：P1；預估 5 h
- 目標：檢查 power stage、ESR zero、LC double pole 與補償網路。
- 驗收條件：提交 loop gain、crossover、phase margin、load/corner matrix；不得只用單一典型點。
- 技術背景：示範條件：VIN 5–12 V、VOUT 1.2 V、IOUT 0–3 A；數值不是產品規格。

### Multi-Rail PMIC — Load transient overshoot root-cause

- Task ID：`20261215-PMI-P02`
- Priority：P1；預估 5 h
- 目標：比較 load step、slew rate、Cout/ESR 與 control response。
- 驗收條件：提供 ΔV、settling time、peak current、測試條件與改善前後比較。
- 技術背景：需標明 load step amplitude、edge rate、Cout bias derating 與 ESR。

### Compute ASIC Tapeout — IR drop hotspot correlation

- Task ID：`20261215-ASIC-C02`
- Priority：P1；預估 5 h
- 目標：比對 dynamic/static IR hotspot 與 high-activity region。
- 驗收條件：提供 worst drop、location、power domain、activity source、decap/strap action。
- 技術背景：需區分 vector-based 與 vectorless activity；不可把估算當 sign-off。

### Compute ASIC Tapeout — Tapeout readiness gate audit

- Task ID：`20261215-ASIC-C03`
- Priority：P1；預估 5 h
- 目標：逐項盤點 STA、DRC、LVS、ERC、antenna、EM/IR、formal、regression。
- 驗收條件：每個 gate 有工具版本、run ID、waiver、owner、reviewer 與狀態。
- 技術背景：GDS release 必須版本鎖定、checksum、waiver closure 與正式簽核。

### 5G RF Transceiver — LNA input matching and noise review

- Task ID：`20261215-RF-R01`
- Priority：P1；預估 5 h
- 目標：檢查 matching network、gain、NF 與穩定度的取捨。
- 驗收條件：提供 S11、gain、NF、stability factor 與 PVT 對照。
- 技術背景：需註明 source impedance、頻帶、de-embedding 與 EM model revision。

### 5G RF Transceiver — PA linearity and load-pull correlation

- Task ID：`20261215-RF-R02`
- Priority：P1；預估 5 h
- 目標：檢查 P1dB、IIP3/ACLR、效率與 load-pull optimum。
- 驗收條件：列出輸出功率、PAE、線性度、load impedance 與 thermal condition。
- 技術背景：不可混用 CW、modulated waveform 與不同平均功率定義。

## 主管要求

1. 不得把尚未執行的模擬或分析寫成 PASS。
2. 每項結果必須附可追溯證據；無證據標示 NOT VERIFIED。
3. Blocker 必須包含影響範圍、根因假設、owner、下一個檢查點。
4. 進度百分比不得只依主觀感受調高。