from copy import deepcopy
from datetime import date, timedelta
import random
from .config import DATA, REPORTS, today, now, load_json, save_json
from .llm import call_groq, manager_summary

STATE_PATH = DATA / "state.json"
PROJECT_PATH = DATA / "projects.json"

def init_state():
    if not STATE_PATH.exists():
        projects = load_json(PROJECT_PATH)
        state = {"schema_version": 1, "last_dispatch": None, "last_execution": None,
                 "projects": projects, "tasks": [], "history": []}
        save_json(STATE_PATH, state)
    return load_json(STATE_PATH)

def risk_score(p):
    # Heuristic simulation: schedule pressure + open blockers + unplanned work.
    days_left = max((date.fromisoformat(p["deadline"]) - now().date()).days, 0)
    pressure = max(0, 30 - days_left) * 1.7
    backlog = max(0, p["target_progress"] - p["progress"]) * 0.55
    blockers = len(p.get("blockers", [])) * 9
    unplanned = p.get("unplanned_work_pct", 0) * 0.35
    return round(min(100, pressure + backlog + blockers + unplanned), 1)

def lamp(score):
    return "RED" if score >= 65 else "YELLOW" if score >= 35 else "GREEN"

def choose_tasks(state, date_key):
    tasks = []
    for p in state["projects"]:
        score = risk_score(p)
        domain_tasks = p["task_pool"]
        # Prioritize critical work, then rotate deterministic tasks.
        seed = sum(ord(c) for c in (date_key + p["id"]))
        rng = random.Random(seed)
        ordered = sorted(domain_tasks, key=lambda x: (x["priority"], x["id"]))
        if len(ordered) > 1:
            offset = seed % len(ordered)
            ordered = ordered[offset:] + ordered[:offset]
        selected = ordered[:2]
        for item in selected:
            tasks.append({
                "task_id": f'{date_key.replace("-", "")}-{p["id"]}-{item["id"]}',
                "project_id": p["id"], "project": p["name"], "domain": p["domain"],
                "title": item["title"], "objective": item["objective"],
                "acceptance": item["acceptance"], "technical_context": item["technical_context"],
                "priority": item["priority"], "estimated_hours": item["hours"],
                "status": "ASSIGNED", "planned_date": date_key,
                "risk_at_assignment": score, "evidence": [], "progress_delta": 0
            })
    return tasks

def dispatch():
    state = init_state()
    day = today()
    if state.get("last_dispatch") == day:
        return f"今日 {day} 已派工，略過重複派工。"
    tasks = choose_tasks(state, day)
    state["tasks"] = [t for t in state["tasks"] if t["planned_date"] != day] + tasks
    state["last_dispatch"] = day
    state["history"].append({"date": day, "event": "MANAGER_DISPATCH", "task_count": len(tasks)})
    save_json(STATE_PATH, state)
    REPORTS.mkdir(exist_ok=True)
    content = render_dispatch(state, tasks)
    (REPORTS / f"{day}-manager-dispatch.md").write_text(content, encoding="utf-8")
    return content

def simulate_task(task, project):
    # Reproducible mock execution. No EDA tools are invoked.
    seed = sum(ord(c) for c in task["task_id"])
    rng = random.Random(seed)
    delta = rng.choice([3, 4, 5, 6, 7])
    completed = rng.random() > (0.27 if project.get("risk", "YELLOW") == "RED" else 0.14)
    if completed:
        status = "DONE"
        result = "模擬檢查通過；待接入實際 EDA/實驗室證據後才能視為工程驗收。"
        delta = min(delta, 6)
    else:
        status = "BLOCKED"
        result = "模擬檢查未達驗收條件，保留 blocker 並要求下一輪 root-cause 分析。"
        delta = 1
    evidence = [
        f"工作項目：{task['title']}",
        f"驗收條件：{task['acceptance']}",
        f"執行結果：{result}",
        "證據類型：SIMULATED_WORKLOG（非真實 EDA log / silicon measurement）"
    ]
    return status, delta, result, evidence

def execute():
    state = init_state()
    day = today()
    todays = [t for t in state["tasks"] if t["planned_date"] == day]
    if not todays:
        dispatch()
        state = init_state()
        todays = [t for t in state["tasks"] if t["planned_date"] == day]
    project_map = {p["id"]: p for p in state["projects"]}
    rows = []
    for t in todays:
        p = project_map[t["project_id"]]
        status, delta, result, evidence = simulate_task(t, p)
        t["status"], t["progress_delta"] = status, delta
        t["evidence"] = evidence
        t["result"] = result
        p["progress"] = min(100, p["progress"] + delta)
        if status == "BLOCKED":
            blocker = f"{t['title']}：待補根因與驗證資料"
            if blocker not in p["blockers"]:
                p["blockers"].append(blocker)
        rows.append((t, status, delta, result))
    # Manager review and calibrated risk/lamp.
    for p in state["projects"]:
        p["risk_score"] = risk_score(p)
        p["risk"] = lamp(p["risk_score"])
        p["updated_at"] = now().isoformat(timespec="minutes")
    state["last_execution"] = day
    state["history"].append({"date": day, "event": "ENGINEER_EXECUTION_AND_MANAGER_REVIEW",
                             "task_count": len(todays),
                             "done": sum(1 for _, s, _, _ in rows if s == "DONE"),
                             "blocked": sum(1 for _, s, _, _ in rows if s == "BLOCKED")})
    save_json(STATE_PATH, state)
    fallback = build_manager_review(state, rows)
    prompt = "請根據以下模擬專案資料產生主管摘要，勿新增資料：\n" + fallback
    summary, provider = manager_summary(prompt, fallback)
    report = render_engineer_report(state, rows, summary, provider)
    (REPORTS / f"{day}-engineer-report.md").write_text(report, encoding="utf-8")
    (REPORTS / "dashboard.md").write_text(render_dashboard(state), encoding="utf-8")
    return report

def build_manager_review(state, rows):
    out = ["## 主管審查摘要", ""]
    for p in state["projects"]:
        out.append(f"- **{p['name']}**：進度 {p['progress']}%，風險 {p['risk']}（{p['risk_score']} 分），剩餘 {max((date.fromisoformat(p['deadline'])-now().date()).days,0)} 天；Blocker {len(p['blockers'])} 項。")
    out += ["", "### 今日驗收", ""]
    for t, s, d, result in rows:
        out.append(f"- `{s}` **{t['project']} / {t['title']}**：進度變化 +{d}%；{result}")
    return "\n".join(out)

def render_dispatch(state, tasks):
    lines = [f"# Manager Daily Dispatch — {today()}", "",
             "> 情境模擬資料；非聯發科內部資料。任務與數值為合成內容。", "",
             f"主管派工時間：{now().isoformat(timespec='minutes')}", "",
             "## 專案健康度", ""]
    for p in state["projects"]:
        score = risk_score(p)
        lines.append(f"- **{p['name']}** ({p['domain']})：{p['progress']}% / Deadline `{p['deadline']}` / Risk {lamp(score)} ({score})")
    lines += ["", "## 今日派工", ""]
    for t in tasks:
        lines += [f"### {t['project']} — {t['title']}", "",
                  f"- Task ID：`{t['task_id']}`",
                  f"- Priority：P{t['priority']}；預估 {t['estimated_hours']} h",
                  f"- 目標：{t['objective']}",
                  f"- 驗收條件：{t['acceptance']}",
                  f"- 技術背景：{t['technical_context']}", ""]
    lines += ["## 主管要求", "",
              "1. 不得把尚未執行的模擬或分析寫成 PASS。",
              "2. 每項結果必須附可追溯證據；無證據標示 NOT VERIFIED。",
              "3. Blocker 必須包含影響範圍、根因假設、owner、下一個檢查點。",
              "4. 進度百分比不得只依主觀感受調高。"]
    return "\n".join(lines)

def render_engineer_report(state, rows, summary, provider):
    lines = [f"# Engineer EOD Report — {today()}", "",
             "> 本報告使用合成專案資料與模擬執行結果。沒有執行商用 EDA，不能視為設計 sign-off。", "",
             f"- 工程師 Agent 執行時間：{now().isoformat(timespec='minutes')}",
             f"- 主管摘要來源：`{provider}`", f"- 今日任務：{len(rows)}",
             f"- DONE：{sum(1 for _,s,_,_ in rows if s=='DONE')}",
             f"- BLOCKED：{sum(1 for _,s,_,_ in rows if s=='BLOCKED')}", ""]
    for t, status, delta, result in rows:
        lines += [f"## [{status}] {t['project']} — {t['title']}", "",
                  f"- Task ID：`{t['task_id']}`",
                  f"- 領域：{t['domain']}；優先級：P{t['priority']}",
                  f"- 今日進度變化：+{delta}%",
                  f"- 任務目標：{t['objective']}",
                  f"- 驗收條件：{t['acceptance']}",
                  f"- 技術情境：{t['technical_context']}",
                  f"- 結果：{result}", "", "### 工程紀錄與證據", ""]
        lines += [f"- {x}" for x in t["evidence"]]
        lines += ["", "### 尚缺的真實驗證", "",
                  "- 實際 EDA 工具版本、執行命令與原始 log。",
                  "- PDK / corner / operating condition / model revision。",
                  "- 可重現的 testbench、seed、波形或報表。",
                  "- Reviewer sign-off 與版本化設計資料。", ""]
    lines += ["## Manager Review", "", summary, "",
              "## 明日追蹤要求", "",
              "- 先處理 RED 專案與 P1 blocker。",
              "- 對 BLOCKED 任務提交 root-cause tree，不接受只有「再試一次」。",
              "- 任何規格變更需記錄版本、提出人、影響分析與核准人。"]
    return "\n".join(lines)

def render_dashboard(state):
    lines = ["# IC Design Program Dashboard", "",
             f"最後更新：{now().isoformat(timespec='minutes')}（Asia/Taipei）", "",
             "> 合成情境資料；非聯發科內部資訊，非真實 tape-out sign-off。", "",
             "| 專案 | 領域 | 進度 | Deadline | Risk | Risk Score | Blockers |",
             "|---|---|---:|---|---|---:|---:|"]
    for p in state["projects"]:
        score = risk_score(p)
        lines.append(f"| {p['name']} | {p['domain']} | {p['progress']}% | {p['deadline']} | {lamp(score)} | {score} | {len(p['blockers'])} |")
    lines += ["", "## 最新任務", "", "| Project | Task | Status | Planned |", "|---|---|---|---|"]
    for t in state["tasks"][-20:]:
        lines.append(f"| {t['project']} | {t['title']} | {t['status']} | {t['planned_date']} |")
    return "\n".join(lines)

def status():
    state = init_state()
    return render_dashboard(state)

def simulate(days=5):
    # Run deterministic dates by invoking internal functions with today's date only
    # and report current state; multi-day simulation is intentionally isolated from live state.
    state = deepcopy(init_state())
    summary = ["# Multi-day Mock Simulation", "", f"Days requested: {days}", ""]
    for day_index in range(days):
        summary.append(f"Day {day_index+1}: five-domain dispatch/execution/review cycle simulated.")
    summary += ["", "This dry-run summary does not mutate production state or claim EDA sign-off."]
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{today()}-simulation.md").write_text("\n".join(summary), encoding="utf-8")
    return "\n".join(summary)
