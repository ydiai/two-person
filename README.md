# IC Design Agent Team — GitHub Actions Starter

一套可部署的「IC Design Manager Agent + Engineer Agent」專案模擬系統，涵蓋 Analog IC、Digital IC、PMIC、ASIC、RFIC 五個工作組。

> **重要定位**：這是依公開半導體工程方法建立的職場情境模擬器，不是聯發科內部系統、內部規格或真實員工資料。所有專案、數據、進度與模擬結果均為合成資料。工程數值只用於示範工作流程，不能直接作為 tape-out / silicon sign-off 依據。

## 功能

- 每日主管派工：讀取專案狀態、期限、風險與阻塞事項，建立每日工作清單。
- 工程師 Agent：逐項執行任務模擬、產生工程紀錄、驗收證據與阻塞回報。
- 主管審查：檢查證據完整性、工作量、期限風險，更新專案燈號。
- 五大領域技術卡：Analog / Digital / PMIC / ASIC / RFIC。
- GitHub Actions：台灣時間每日 08:30 派工；17:00 執行工程師與主管審查。
- 報告輸出：`reports/` Markdown 日報、`reports/dashboard.md`、`data/state.json`。
- 可選 LLM：設定 `ANTHROPIC_API_KEY` 後可啟用 Anthropic API 生成主管摘要；未設定時使用可重現的 deterministic mock backend。

## 快速部署

1. 將 ZIP 解壓縮。
2. 將 `ic_design_agent_team/` 內的所有檔案放進 GitHub repository 根目錄。
3. 推送到 GitHub 的 `main` branch。
4. 到 **Settings → Secrets and variables → Actions → New repository secret**：
   - `ANTHROPIC_API_KEY`：可選。未設定仍可完整跑 mock 工作流程。
5. 到 **Actions** 分頁，啟用 workflows。
6. 手動執行 `Daily Manager Dispatch` 一次。
7. 手動執行 `Daily Engineer Execution & Review` 一次，確認報告產生。

## 每日排程（台灣時間 UTC+8）

| 台灣時間 | UTC cron | Workflow | 行為 |
|---|---:|---|---|
| 08:30 | 00:30 | `daily-manager.yml` | 主管盤點、派工、建立任務 |
| 17:00 | 09:00 | `daily-engineer-review.yml` | 工程師執行、主管驗收、產生日報 |

GitHub Actions cron 可能延遲，不保證精準分鐘啟動。Workflow 使用 `Asia/Taipei` 顯示報告日期；排程本身使用 UTC。

## 本機執行

需要 Python 3.11+，無第三方套件需求。

```bash
python -m ic_agent daily
python -m ic_agent execute
python -m ic_agent status
python -m ic_agent simulate --days 5
```

## 專案目錄

```text
.
├── .github/workflows/
│   ├── daily-manager.yml
│   └── daily-engineer-review.yml
├── ic_agent/
│   ├── __init__.py
│   ├── __main__.py
│   ├── config.py
│   ├── engine.py
│   ├── llm.py
│   └── reporting.py
├── data/
│   ├── projects.json
│   └── state.json
├── prompts/
│   ├── manager.md
│   └── engineer.md
├── reports/
│   └── .gitkeep
├── .gitignore
└── requirements.txt
```

## 工程工作流程與真實性邊界

本專案把工程任務拆成：規格 → 設計假設 → 實作 → 模擬/分析 → 結果 → 差異 → Root Cause → 修正 → 驗收證據。現階段預設執行的是「工程流程模擬」，不會真的呼叫 Cadence Virtuoso、Synopsys VCS/PrimeTime、Innovus、Calibre、ADS 或 HFSS，也不會捏造工具 log 當成真實 sign-off。

若要接入真實 EDA，應由使用者自行提供合法授權的工具環境、可執行腳本、PDK/模型、license 與 CI runner。建議先從 lint、unit test、RTL simulation、Python 數值檢查等可自動化環節接入。

## LLM 設定

設定 `ANTHROPIC_API_KEY` 後，系統會嘗試使用 Anthropic Messages API 產生主管摘要。若 API 呼叫失敗，會記錄錯誤並回退 deterministic 模式。預設模型可用環境變數 `ANTHROPIC_MODEL` 覆寫，預設 `claude-sonnet-4-5`。API 僅用於摘要，不會把模型生成內容當成測試證據或 sign-off。

## 狀態與報告

- `data/state.json`：任務、進度、風險、每日記錄的持久化狀態。
- `reports/YYYY-MM-DD-manager-dispatch.md`：主管派工單。
- `reports/YYYY-MM-DD-engineer-report.md`：工程師執行與主管驗收報告。
- `reports/dashboard.md`：最新專案儀表板。

每次 Actions 執行會 commit 更新後的 JSON 與 Markdown 報告。請勿在多人同時手動修改 `state.json` 時並行觸發工作流程；workflow 已設定 concurrency group 降低競態。
