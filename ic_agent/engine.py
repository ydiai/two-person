from .eda.ngspice_runner import run_ngspice
import random
from datetime import date

from .config import DATA, REPORTS, today, now, load_json, save_json
from .llm import call_groq, manager_summary


STATE_PATH = DATA / "state.json"
PROJECT_PATH = DATA / "projects.json"


# ============================================================
# 1. STATE MANAGEMENT
# ============================================================

def init_state():
    if not STATE_PATH.exists():
        projects = load_json(PROJECT_PATH)

        state = {
            "schema_version": 1,
            "last_dispatch": None,
            "last_execution": None,
            "projects": projects,
            "tasks": [],
            "history": []
        }

        save_json(STATE_PATH, state)

    return load_json(STATE_PATH)


def risk_score(project):
    """專案風險評分，並非 EDA 驗證結果。"""

    days_left = max(
        (date.fromisoformat(project["deadline"]) - now().date()).days,
        0
    )

    pressure = max(0, 30 - days_left) * 1.7

    backlog = max(
        0,
        project["target_progress"] - project["progress"]
    ) * 0.55

    blockers = len(project.get("blockers", [])) * 9

    unplanned = (
        project.get("unplanned_work_pct", 0) * 0.35
    )

    return round(
        min(100, pressure + backlog + blockers + unplanned),
        1
    )


def lamp(score):
    if score >= 65:
        return "RED"

    if score >= 35:
        return "YELLOW"

    return "GREEN"


# ============================================================
# 2. MANAGER TASK DISPATCH
# ============================================================

def choose_tasks(state, date_key):

    tasks = []

    for project in state["projects"]:

        score = risk_score(project)

        domain_tasks = project.get("task_pool", [])

        if not domain_tasks:
            continue

        seed = sum(
            ord(c) for c in (
                date_key + project["id"]
            )
        )

        rng = random.Random(seed)

        ordered = sorted(
            domain_tasks,
            key=lambda item: (
                item.get("priority", 99),
                item.get("id", "")
            )
        )

        if len(ordered) > 1:
            offset = seed % len(ordered)

            ordered = (
                ordered[offset:] + ordered[:offset]
            )

        selected = ordered[:2]

        for item in selected:

            tasks.append({
                "task_id": (
                    f'{date_key.replace("-", "")}-'
                    f'{project["id"]}-'
                    f'{item["id"]}'
                ),

                "project_id": project["id"],
                "project": project["name"],
                "domain": project["domain"],

                "title": item["title"],
                "objective": item["objective"],
                "acceptance": item["acceptance"],

                "technical_context": item.get(
                    "technical_context", ""
                ),
                
                "simulation_enabled": item.get(
                "simulation_enabled", False
                ),
                
                "spice_netlist": item.get(
                    "spice_netlist", ""
                ),
                
                "simulation_specs": item.get(
                    "simulation_specs", {}
                ),
                
                "simulation_config": item.get(
                    "simulation_config", {}
                ),

                "priority": item.get("priority", 3),
                "estimated_hours": item.get("hours", 0),

                "status": "ASSIGNED",
                "planned_date": date_key,

                "risk_at_assignment": score,

                "evidence": [],
                "progress_delta": 0
            })

    return tasks


def dispatch():

    state = init_state()

    day = today()

    if state.get("last_dispatch") == day:
        return f"今日 {day} 已派工，略過重複派工。"

    tasks = choose_tasks(state, day)

    state["tasks"] = [
        task for task in state["tasks"]
        if task["planned_date"] != day
    ] + tasks

    state["last_dispatch"] = day

    state["history"].append({
        "date": day,
        "event": "MANAGER_DISPATCH",
        "task_count": len(tasks)
    })

    save_json(STATE_PATH, state)

    REPORTS.mkdir(exist_ok=True)

    report = render_dispatch(state, tasks)

    (REPORTS / f"{day}-manager-dispatch.md").write_text(
        report,
        encoding="utf-8"
    )

    return report


# ============================================================
# 3. FIVE IC ENGINEERING DOMAINS
# ============================================================

DOMAIN_ENGINEERING_RULES = {

    "ANALOG": """
你是資深 Analog IC Design Engineer。

專業範圍：
- OTA
- Op-Amp
- Differential Pair
- Current Mirror
- Bias Circuit
- Noise
- Offset
- CMRR
- PSRR
- Gain
- GBW
- Phase Margin
- Slew Rate
- Stability
- AFE

分析項目：
- DC Operating Point
- Small-Signal Analysis
- Frequency Response
- Noise Analysis
- PVT Corners
- Monte Carlo
- Mismatch Analysis
""",

    "DIGITAL": """
你是資深 Digital IC Design Engineer。

專業範圍：
- RTL Design
- FSM
- Pipeline
- CDC
- RDC
- STA
- Setup Time
- Hold Time
- Clock Tree
- Reset
- Power
- Area

分析項目：
- RTL Architecture
- Timing Constraints
- Clock Domain
- Reset Strategy
- Lint
- Formal Verification
- Synthesis
- Static Timing Analysis
""",

    "PMIC": """
你是資深 Power Management IC Engineer。

專業範圍：
- Buck Converter
- Boost Converter
- Buck-Boost
- LDO
- Gate Driver
- Current Limit
- Soft Start
- Compensation
- Loop Stability
- Transient Response
- Efficiency
- Thermal

分析項目：
- Power Stage
- Inductor Selection
- Capacitor Selection
- Compensation Network
- Load Transient
- Efficiency
- Protection
- Thermal Analysis
""",

    "ASIC": """
你是資深 ASIC Design Engineer。

專業範圍：
- RTL-to-GDSII
- Synthesis
- Floorplan
- Placement
- CTS
- Routing
- STA
- PPA
- IR Drop
- Electromigration
- DFT
- DRC
- LVS
- Signoff

分析項目：
- Design Flow
- Timing Closure
- Area Optimization
- Power Optimization
- Physical Design
- Signoff Requirements
""",

    "RFIC": """
你是資深 RFIC Design Engineer。

專業範圍：
- LNA
- PA
- Mixer
- VCO
- PLL
- RF Filter
- Impedance Matching
- S11
- S21
- Noise Figure
- Gain
- Linearity
- IIP3
- P1dB
- Phase Noise

分析項目：
- RF Architecture
- Matching Network
- Stability
- Noise
- Linearity
- Parasitic Effects
- PVT
"""
}


def identify_domain(domain):

    value = str(domain or "").strip().upper()

    if "PMIC" in value or "POWER MANAGEMENT" in value:
        return "PMIC"

    if (
        "RFIC" in value
        or value == "RF"
        or "RADIO FREQUENCY" in value
    ):
        return "RFIC"

    if (
        "ASIC" in value
        or "SOC" in value
        or "RTL" in value
    ):
        return "ASIC"

    if "DIGITAL" in value:
        return "DIGITAL"

    if "ANALOG" in value or "MIXED SIGNAL" in value:
        return "ANALOG"

    return None


# ============================================================
# 4. ENGINEER PROMPT GENERATOR
# ============================================================

def build_engineer_prompt(task, project):

    domain = identify_domain(
        task.get("domain") or project.get("domain")
    )

    if domain is None:
        raise ValueError(
            "Unsupported IC domain: "
            f"{task.get('domain') or project.get('domain')}"
        )

    rules = DOMAIN_ENGINEERING_RULES[domain]

    return f"""
你是 IC Design 專業工程師 Agent。

{rules}

==================================================
PROJECT INFORMATION
==================================================

Project:
{project.get("name", "Unknown")}

Domain:
{task.get("domain", "Unknown")}

Task ID:
{task.get("task_id", "N/A")}

Task:
{task.get("title", "N/A")}

Objective:
{task.get("objective", "N/A")}

Acceptance Criteria:
{task.get("acceptance", "N/A")}

Technical Context:
{task.get("technical_context", "N/A")}

Priority:
{task.get("priority", "N/A")}

Estimated Hours:
{task.get("estimated_hours", "N/A")}

==================================================
ENGINEERING REQUIREMENTS
==================================================

1. 分析設計目標及技術需求。
2. 提出合理的電路或系統架構。
3. 提供必要公式及計算方法。
4. 分析性能、功耗、面積及可靠度。
5. 分析 PVT、Corner、製程風險。
6. 對照 Acceptance Criteria。
7. 提出 EDA 驗證計畫。
8. 指出目前缺少的設計資料。
9. 提出下一步工程行動。

==================================================
EVIDENCE INTEGRITY
==================================================

目前沒有提供實際 EDA Log、模擬波形、
晶片量測資料或 Signoff 報告。

禁止：
- 假造 SPICE 模擬結果。
- 假造 RTL Simulation 結果。
- 假造 STA、PPA 結果。
- 假造 DRC、LVS PASS。
- 假造晶片量測結果。
- 將 AI 推論當成實際驗證。

所有未驗證結果必須標示 NOT VERIFIED。

==================================================
REPORT FORMAT
==================================================

請使用繁體中文及專業英文術語。

## 1. Executive Summary

## 2. Requirements and Assumptions

## 3. Architecture and Design Approach

## 4. Technical Analysis and Equations

## 5. Key Parameters and Constraints

## 6. Risk and Failure Mode Analysis

## 7. Acceptance Criteria Review

## 8. Verification Plan and Required EDA Evidence

## 9. Missing Information

## 10. Recommended Next Actions

最後列出：

Evidence Type: AI_ANALYSIS
Verification Status: NOT VERIFIED
EDA Execution: NOT EXECUTED
Silicon Measurement: NOT PROVIDED
"""


# ============================================================
# 5. REAL GROQ ENGINEER EXECUTION
# ============================================================


def analyze_task(task, project):

    try:

        prompt = build_engineer_prompt(
            task,
            project
        )

        ai_result = call_groq(
            prompt=prompt,
            agent="Engineer",
            project=project.get(
                "name",
                task.get("project", "IC Design")
            ),
            max_tokens=3000
        )

        if not ai_result or not ai_result.strip():
            raise RuntimeError(
                "Groq returned empty response."
            )

        evidence = [
            "Evidence Type: AI_ANALYSIS",
            "Provider: GROQ",
            "Verification Status: NOT VERIFIED"
        ]

        spice_result = {
            "status": "NOT_CONFIGURED",
            "verified": False,
            "message": "No SPICE Netlist configured."
        }

        domain = identify_domain(
            task.get("domain") or project.get("domain")
        )

        # 只對 Analog 任務執行 ngspice
        if (
            domain == "ANALOG"
            and task.get("simulation_enabled") is True
            and task.get("spice_netlist")
        ):

            spice_result = run_ngspice(
                netlist=task["spice_netlist"],
                task_id=task.get("task_id", "unknown")
            )

            evidence.extend([
                "EDA Tool: ngspice",
                "EDA Execution: " + spice_result["status"],
                "EDA Verified: NO"
            ])

            if spice_result.get("log"):
                evidence.append(
                    "SPICE Log: " + spice_result["log"]
                )

            if spice_result.get("result_file"):
                evidence.append(
                    "SPICE Result: " +
                    spice_result["result_file"]
                )

        else:

            evidence.append(
                "EDA Execution: NOT CONFIGURED"
            )

        combined_result = (
            ai_result.strip()
            + "\n\n## ngspice Execution Result\n\n"
            + str(spice_result)
            + "\n\n注意：模擬程序執行完成不等於設計驗證通過。"
        )

        return {
            "status": "ANALYZED",
            "progress_delta": 0,
            "result": combined_result,
            "evidence": evidence,
            "provider": "GROQ",
            "spice_result": spice_result,
            "verification_status": "NOT VERIFIED"
        }

    except Exception as error:

        return {
            "status": "BLOCKED",
            "progress_delta": 0,

            "result": (
                f"Engineer 分析失敗："
                f"{type(error).__name__}: {error}"
            ),

            "evidence": [
                "Evidence Type: API_OR_ENGINE_ERROR",
                "Verification Status: NOT VERIFIED",
                "EDA Execution: NOT CONFIRMED"
            ],

            "provider": "NONE",
            "verification_status": "NOT VERIFIED"
        }

# ============================================================
# 6. MANAGER REVIEW
# ============================================================

def build_manager_review(state, rows):

    output = [
        "## 主管審查摘要",
        ""
    ]

    for project in state["projects"]:

        score = risk_score(project)

        days_left = max(
            (
                date.fromisoformat(project["deadline"])
                - now().date()
            ).days,
            0
        )

        output.append(
            f"- **{project['name']}**："
            f"進度 {project['progress']}%，"
            f"風險 {lamp(score)} ({score})，"
            f"剩餘 {days_left} 天，"
            f"Blocker {len(project.get('blockers', []))} 項。"
        )

    output += [
        "",
        "### 今日 Engineer 分析結果",
        ""
    ]

    for task, status, delta, result in rows:

        output.append(
            f"- **{status}** "
            f"{task['project']} / {task['title']}："
            f"進度變化 +{delta}%；"
            f"{result[:1000]}"
        )

    output += [
        "",
        "注意：ANALYZED 僅代表 AI 已產生分析。",
        "不代表 EDA 驗證、晶片量測或設計通過。"
    ]

    return "\n".join(output)


# ============================================================
# 7. ENGINEER EXECUTION
# ============================================================

def execute():

    state = init_state()

    day = today()

    todays = [
        task for task in state["tasks"]
        if task["planned_date"] == day
    ]

    if not todays:

        dispatch()

        state = init_state()

        todays = [
            task for task in state["tasks"]
            if task["planned_date"] == day
        ]

    project_map = {
        project["id"]: project
        for project in state["projects"]
    }

    rows = []

    for task in todays:

        project = project_map[task["project_id"]]

        analysis = analyze_task(
            task,
            project
        )

        status = analysis["status"]

        # AI 分析不會自動增加工程完成率
        delta = 0

        result = analysis["result"]

        task["status"] = status
        task["progress_delta"] = delta
        task["result"] = result

        task["evidence"] = analysis["evidence"]
        task["provider"] = analysis["provider"]
        task["spice_result"] = analysis.get(
            "spice_result",
            {
                "status": "NOT_CONFIGURED",
                "verified": False
            }
        )
        
        task["verification_status"] = "NOT VERIFIED"

        if status == "BLOCKED":

            blocker = (
                f"{task['title']}："
                "Engineer API 或任務資料發生問題。"
            )

            blockers = project.setdefault(
                "blockers",
                []
            )

            if blocker not in blockers:
                blockers.append(blocker)

        rows.append(
            (task, status, delta, result)
        )

    # 更新風險，不更新專案完成率
    for project in state["projects"]:

        project["risk_score"] = risk_score(project)

        project["risk"] = lamp(
            project["risk_score"]
        )

        project["updated_at"] = now().isoformat(
            timespec="minutes"
        )

    state["last_execution"] = day

    state["history"].append({
        "date": day,
        "event": "GROQ_ENGINEER_EXECUTION",
        "task_count": len(todays),

        "analyzed": sum(
            1 for _, s, _, _ in rows
            if s == "ANALYZED"
        ),

        "blocked": sum(
            1 for _, s, _, _ in rows
            if s == "BLOCKED"
        ),

        "progress_delta": 0
    })

    save_json(
        STATE_PATH,
        state
    )

    # Manager 審查
    fallback = build_manager_review(
        state,
        rows
    )

    prompt = (
        "你是 IC Design Program Manager。"
        "請審查 Engineer 的 AI 工程分析。"
        "不得把 AI 推論當成 EDA 驗證結果。"
        "請指出風險、缺少證據、阻塞事項及下一步工作。\n\n"
        + fallback
    )

    summary, provider = manager_summary(
        prompt,
        fallback
    )

    report = render_engineer_report(
        state,
        rows,
        summary,
        provider
    )

    REPORTS.mkdir(exist_ok=True)

    (REPORTS / f"{day}-engineer-report.md").write_text(
        report,
        encoding="utf-8"
    )

    (REPORTS / "dashboard.md").write_text(
        render_dashboard(state),
        encoding="utf-8"
    )

    return report


# ============================================================
# 8. REPORT GENERATION
# ============================================================

def render_dispatch(state, tasks):

    lines = [
        f"# Manager Daily Dispatch — {today()}",
        "",
        f"派工時間：{now().isoformat(timespec='minutes')}",
        "",
        "## 專案健康度",
        ""
    ]

    for project in state["projects"]:

        score = risk_score(project)

        lines.append(
            f"- **{project['name']}** "
            f"({project['domain']})："
            f"{project['progress']}% / "
            f"Deadline `{project['deadline']}` / "
            f"Risk {lamp(score)} ({score})"
        )

    lines += [
        "",
        "## 今日派工",
        ""
    ]

    for task in tasks:

        lines += [
            f"### {task['project']} — {task['title']}",
            "",
            f"- Task ID：`{task['task_id']}`",
            f"- Priority：P{task['priority']}",
            f"- 預估時間：{task['estimated_hours']} 小時",
            f"- 目標：{task['objective']}",
            f"- 驗收條件：{task['acceptance']}",
            f"- 技術背景：{task['technical_context']}",
            ""
        ]

    lines += [
        "## Manager 指示",
        "",
        "1. 每項工程分析必須標示證據來源。",
        "2. 不得將 AI 分析當成模擬或量測結果。",
        "3. 沒有 EDA 證據不得標記 PASS。",
        "4. 未經驗證不得提高專案完成率。"
    ]

    return "\n".join(lines)


def render_engineer_report(
    state,
    rows,
    summary,
    provider
):

    analyzed = sum(
        1 for _, s, _, _ in rows
        if s == "ANALYZED"
    )

    blocked = sum(
        1 for _, s, _, _ in rows
        if s == "BLOCKED"
    )

    lines = [
        f"# Engineer EOD Report — {today()}",
        "",
        "> 本報告為 Groq AI 工程分析，不代表 EDA 驗證或晶片實測。",
        "",
        f"- 執行時間：{now().isoformat(timespec='minutes')}",
        f"- Manager 摘要來源：{provider}",
        f"- 今日任務：{len(rows)}",
        f"- ANALYZED：{analyzed}",
        f"- BLOCKED：{blocked}",
        "- EDA Execution：NOT EXECUTED",
        "- Silicon Measurement：NOT PROVIDED",
        "- Verification Status：NOT VERIFIED",
        ""
    ]

    for task, status, delta, result in rows:

        lines += [
            f"## [{status}] {task['project']} — {task['title']}",
            "",
            f"- Task ID：`{task['task_id']}`",
            f"- 領域：{task['domain']}",
            f"- 優先級：P{task['priority']}",
            f"- 今日進度變化：+{delta}%",
            f"- 目標：{task['objective']}",
            f"- 驗收條件：{task['acceptance']}",
            f"- Provider：{task.get('provider', 'UNKNOWN')}",
            "",
            "### Engineering Analysis",
            "",
            result,
            "",
            "### Evidence",
            ""
        ]

        lines.extend(
            f"- {item}"
            for item in task.get("evidence", [])
        )

        lines += [
            "",
            "### 尚缺的驗證資料",
            "",
            "- EDA 工具版本及原始執行 Log。",
            "- PDK、Corner、Operating Conditions。",
            "- Testbench、模擬波形或工具報表。",
            "- 實際量測或 Signoff 證據。",
            ""
        ]

    lines += [
        "## Manager Review",
        "",
        summary,
        "",
        "## Next Actions",
        "",
        "- 處理 BLOCKED 任務。",
        "- 補齊缺少的工程規格。",
        "- 執行實際 EDA 驗證。",
        "- 未取得證據前維持 NOT VERIFIED。"
    ]

    return "\n".join(lines)


# ============================================================
# 9. DASHBOARD
# ============================================================

def render_dashboard(state):

    lines = [
        "# IC Design Program Dashboard",
        "",
        f"最後更新：{now().isoformat(timespec='minutes')}",
        "",
        "| 專案 | 領域 | 進度 | Deadline | Risk | Risk Score | Blockers |",
        "|---|---|---:|---|---|---:|---:|"
    ]

    for project in state["projects"]:

        score = risk_score(project)

        lines.append(
            f"| {project['name']} | "
            f"{project['domain']} | "
            f"{project['progress']}% | "
            f"{project['deadline']} | "
            f"{lamp(score)} | "
            f"{score} | "
            f"{len(project.get('blockers', []))} |"
        )

    lines += [
        "",
        "## 最新任務",
        "",
        "| Project | Task | Status | Provider | Verification |",
        "|---|---|---|---|---|"
    ]

    for task in state["tasks"][-20:]:

        lines.append(
            f"| {task['project']} | "
            f"{task['title']} | "
            f"{task['status']} | "
            f"{task.get('provider', 'N/A')} | "
            f"{task.get('verification_status', 'NOT VERIFIED')} |"
        )

    return "\n".join(lines)


# ============================================================
# 10. STATUS
# ============================================================

def status():

    state = init_state()

    return render_dashboard(state)


# ============================================================
# 11. MOCK SIMULATION
# ============================================================

def simulate(days=5):

    summary = [
        "# IC Agent Mock Simulation",
        "",
        f"Days: {days}",
        "",
        "This is a mock simulation only.",
        "It does not represent actual EDA execution."
    ]

    REPORTS.mkdir(exist_ok=True)

    (REPORTS / f"{today()}-simulation.md").write_text(
        "\n".join(summary),
        encoding="utf-8"
    )

    return "\n".join(summary)
