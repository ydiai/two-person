import json
import random
import traceback
from datetime import date
from pathlib import Path

from .config import DATA, REPORTS, today, now, load_json, save_json
from .llm import call_groq, manager_summary
from .eda.ngspice_runner import run_ngspice


STATE_PATH = DATA / "state.json"
PROJECT_PATH = DATA / "projects.json"

TASKS_PER_DAY = 5
EDA_TIMEOUT = 120

try:
    from .eda.spice_parser import parse_ngspice_result
except ImportError:
    parse_ngspice_result = None


# ============================================================
# 1. DIRECTORY AND STATE MANAGEMENT
# ============================================================

def ensure_directories():
    DATA.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)


def init_state():
    """
    Load runtime state and synchronize project definitions.

    projects.json:
        Official project and task definitions.

    state.json:
        Runtime progress, task execution, history and blockers.

    Preserve runtime progress and blockers.
    Refresh task_pool from projects.json.
    """

    ensure_directories()

    project_definitions = load_json(PROJECT_PATH)

    if not isinstance(project_definitions, list):
        raise ValueError("projects.json must contain a JSON array.")

    if not STATE_PATH.exists():
        state = {
            "schema_version": 1,
            "last_dispatch": None,
            "last_execution": None,
            "projects": project_definitions,
            "tasks": [],
            "history": []
        }
        save_json(STATE_PATH, state)
        return state

    state = load_json(STATE_PATH)

    state.setdefault("schema_version", 1)
    state.setdefault("last_dispatch", None)
    state.setdefault("last_execution", None)
    state.setdefault("projects", [])
    state.setdefault("tasks", [])
    state.setdefault("history", [])

    definitions_by_id = {
        p["id"]: p
        for p in project_definitions
        if p.get("id")
    }

    existing_ids = set()

    for project in state["projects"]:
        project_id = project.get("id")

        if not project_id:
            continue

        existing_ids.add(project_id)

        definition = definitions_by_id.get(project_id)

        if not definition:
            continue

        # Refresh task definitions.
        project["task_pool"] = definition.get(
            "task_pool",
            project.get("task_pool", [])
        )

        # Update static project information.
        # Do not overwrite runtime progress or blockers.
        for key in (
            "name",
            "domain",
            "deadline",
            "target_progress",
            "unplanned_work_pct"
        ):
            if key in definition:
                project[key] = definition[key]

    # Add new projects.
    for definition in project_definitions:
        project_id = definition.get("id")

        if project_id and project_id not in existing_ids:
            state["projects"].append(definition.copy())

    save_json(STATE_PATH, state)

    return state


def save_state(state):
    ensure_directories()
    save_json(STATE_PATH, state)


# ============================================================
# 2. PROJECT RISK MANAGEMENT
# ============================================================

def risk_score(project):
    """
    Project risk score.
    This is a project management indicator,
    not an EDA verification result.
    """

    deadline = date.fromisoformat(project["deadline"])
    days_left = max((deadline - now().date()).days, 0)

    progress = float(project.get("progress", 0))
    target = float(project.get("target_progress", 0))
    unplanned = float(project.get("unplanned_work_pct", 0))

    progress_gap = max(target - progress, 0)

    if days_left <= 7:
        deadline_risk = 35
    elif days_left <= 14:
        deadline_risk = 25
    elif days_left <= 30:
        deadline_risk = 15
    else:
        deadline_risk = 5

    progress_risk = min(progress_gap * 0.8, 30)
    unplanned_risk = min(unplanned * 0.35, 20)
    blocker_risk = min(len(project.get("blockers", [])) * 5, 15)

    score = (
        deadline_risk
        + progress_risk
        + unplanned_risk
        + blocker_risk
    )

    return round(min(score, 100), 1)


def lamp(score):
    if score >= 70:
        return "RED"
    elif score >= 40:
        return "YELLOW"
    return "GREEN"


# ============================================================
# 3. TASK SELECTION
# ============================================================

def choose_tasks(state, date_key):
    """
    Select daily engineering tasks.

    Higher priority number = lower priority.
    One project can contribute multiple tasks,
    depending on available task_pool.
    """

    candidates = []

    for project in state.get("projects", []):

        project_id = project.get("id")
        domain = project.get("domain", "Unknown")

        for item in project.get("task_pool", []):

            task = {
                "task_id": item.get("id"),
                "project_id": project_id,
                "project_name": project.get("name"),
                "domain": domain,

                "title": item.get("title", ""),
                "objective": item.get("objective", ""),
                "acceptance": item.get("acceptance", ""),
                "technical_context": item.get(
                    "technical_context", ""
                ),

                "priority": item.get("priority", 3),
                "hours": item.get("hours", 4),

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

                "status": "PENDING",
                "created_at": date_key,
                "ai_analysis": "",
                "simulation_result": None,
                "verification_result": None,
                "verification_status": "NOT VERIFIED",
                "evidence": []
            }

            candidates.append(task)

    # Sort by priority and use a daily deterministic shuffle
    # for tasks with equal priority.
    rng = random.Random(date_key)

    candidates.sort(
        key=lambda x: (
            x.get("priority", 3),
            rng.random()
        )
    )

    return candidates[:TASKS_PER_DAY]


# ============================================================
# 4. MANAGER DISPATCH
# ============================================================

def dispatch():
    state = init_state()

    date_key = now().date().isoformat()

    if state.get("last_dispatch") == date_key:
        return {
            "status": "ALREADY_DISPATCHED",
            "date": date_key,
            "message": "Today's tasks have already been dispatched."
        }

    selected_tasks = choose_tasks(state, date_key)

    state["tasks"] = selected_tasks
    state["last_dispatch"] = date_key

    save_state(state)

    report = render_dispatch(state, selected_tasks, date_key)

    report_path = REPORTS / f"dispatch_{date_key}.md"
    report_path.write_text(report, encoding="utf-8")

    return {
        "status": "DISPATCHED",
        "date": date_key,
        "task_count": len(selected_tasks),
        "report": str(report_path),
        "tasks": [
            {
                "task_id": t["task_id"],
                "project": t["project_id"],
                "title": t["title"]
            }
            for t in selected_tasks
        ]
    }


# ============================================================
# 5. ENGINEER AI ANALYSIS
# ============================================================

DOMAIN_ENGINEERING_RULES = {

    "Analog IC": """
    Focus on:
    - OTA architecture
    - Biasing and operating point
    - Compensation
    - Phase margin
    - Unity gain bandwidth
    - Noise
    - PSRR and CMRR
    - PVT corners
    - Device operating regions

    Never claim silicon validation without measurement evidence.
    """,

    "Digital IC": """
    Focus on:
    - RTL quality
    - CDC
    - RDC
    - STA
    - Setup and hold
    - Reset sequencing
    - Lint
    - Formal verification
    - Synthesis constraints

    Never claim timing signoff without actual STA reports.
    """,

    "PMIC": """
    Focus on:
    - Buck and boost topology
    - Loop compensation
    - Transient response
    - Efficiency
    - MOSFET losses
    - Inductor losses
    - Thermal analysis
    - Protection mechanisms

    Never claim hardware validation without test evidence.
    """,

    "ASIC": """
    Focus on:
    - Timing closure
    - Critical path
    - ECO
    - IR drop
    - EM
    - DRC and LVS
    - Formal equivalence
    - Tapeout readiness

    Never claim signoff without actual EDA reports.
    """,

    "RFIC": """
    Focus on:
    - S parameters
    - Impedance matching
    - Noise figure
    - Stability
    - PA linearity
    - Load pull
    - Phase noise
    - PVT and EM effects

    Never claim measured RF performance without measurement evidence.
    """
}


def build_engineer_prompt(task):
    domain = task.get("domain", "Unknown")

    domain_rules = DOMAIN_ENGINEERING_RULES.get(
        domain,
        "Provide technically rigorous engineering analysis."
    )

    return f"""
You are a senior semiconductor IC design engineer.

TASK INFORMATION
----------------

Project: {task.get("project_name")}
Project ID: {task.get("project_id")}
Domain: {domain}

Task ID: {task.get("task_id")}
Title: {task.get("title")}

Objective:
{task.get("objective")}

Acceptance criteria:
{task.get("acceptance")}

Technical context:
{task.get("technical_context")}

DOMAIN ENGINEERING REQUIREMENTS
-------------------------------

{domain_rules}

RESPONSE FORMAT
---------------

1. Executive Summary
2. Engineering Background
3. Technical Analysis
4. Key Equations
5. Potential Design Risks
6. Recommended Engineering Actions
7. Required EDA Verification
8. Required Evidence
9. Unresolved Questions

IMPORTANT RULES
---------------

- Separate assumptions from verified facts.
- Never invent simulation results.
- Never invent PDK parameters.
- Never invent silicon measurement results.
- If data is missing, state NOT PROVIDED.
- If a simulation has not been run, state NOT EXECUTED.
- Do not claim PASS without actual verification evidence.
"""


def normalize_ai_response(result):
    """
    Normalize different llm.py response formats.
    """

    if isinstance(result, tuple):
        return str(result[0])

    if isinstance(result, dict):
        return str(
            result.get("content")
            or result.get("text")
            or result
        )

    return str(result)


def analyze_task(task):

    prompt = build_engineer_prompt(task)

    result = {
        "ai_analysis": "",
        "ai_status": "NOT EXECUTED",
        "simulation_result": None,
        "verification_result": None,
        "verification_status": "NOT VERIFIED",
        "evidence": []
    }

    # --------------------------------------------------------
    # A. Groq engineering analysis
    # --------------------------------------------------------

    try:
        ai_response = call_groq(prompt)

        result["ai_analysis"] = normalize_ai_response(
            ai_response
        )

        result["ai_status"] = "COMPLETED"

        result["evidence"].append("GROQ_AI_ANALYSIS")

    except Exception as exc:

        result["ai_analysis"] = (
            "AI analysis failed: " + str(exc)
        )

        result["ai_status"] = "FAILED"

    # --------------------------------------------------------
    # B. ngspice execution
    # --------------------------------------------------------

    domain = task.get("domain", "")
    simulation_enabled = task.get(
        "simulation_enabled", False
    )

    netlist = task.get("spice_netlist", "")

    if domain == "Analog IC" and simulation_enabled:

        if not netlist.strip():

            result["simulation_result"] = {
                "status": "NOT_CONFIGURED",
                "message": "SPICE netlist is empty."
            }

        else:

            try:
                spice_result = run_ngspice(
                    netlist=netlist,
                    task_id=task.get("task_id", "UNKNOWN"),
                    timeout=EDA_TIMEOUT
                )

                result["simulation_result"] = spice_result

                spice_status = str(
                    spice_result.get("status", "UNKNOWN")
                ).upper()

                if spice_status == "EXECUTED":
                    result["evidence"].append(
                        "NGSPICE_EXECUTION"
                    )

                    # ------------------------------------------------
                    # C. Parse actual simulation output
                    # ------------------------------------------------

                    if parse_ngspice_result is not None:

                        try:
                            parser_result = parse_ngspice_result(
                                simulation_result=spice_result,
                                specifications=task.get(
                                    "simulation_specs", {}
                                )
                            )

                            result["verification_result"] = (
                                parser_result
                            )

                            parser_status = str(
                                parser_result.get(
                                    "status",
                                    parser_result.get(
                                        "overall_status",
                                        "NOT VERIFIED"
                                    )
                                )
                            ).upper()

                            if parser_status == "PASS":
                                result["verification_status"] = "PASS"

                            elif parser_status == "FAIL":
                                result["verification_status"] = "FAIL"

                            else:
                                result["verification_status"] = (
                                    "NOT VERIFIED"
                                )

                            if result["verification_status"] in (
                                "PASS",
                                "FAIL"
                            ):
                                result["evidence"].append(
                                    "PARSER_VERIFICATION"
                                )

                        except Exception as exc:

                            result["verification_result"] = {
                                "status": "NOT VERIFIED",
                                "error": str(exc)
                            }

                    else:

                        result["verification_result"] = {
                            "status": "NOT VERIFIED",
                            "message": "SPICE parser unavailable."
                        }

                else:

                    result["verification_result"] = {
                        "status": "NOT VERIFIED",
                        "message": (
                            "ngspice did not complete successfully."
                        )
                    }

            except Exception as exc:

                result["simulation_result"] = {
                    "status": "EXECUTION_ERROR",
                    "error": str(exc),
                    "traceback": traceback.format_exc()
                }

    elif domain == "Analog IC":

        result["simulation_result"] = {
            "status": "NOT_CONFIGURED",
            "message": (
                "Simulation is disabled or no simulation "
                "configuration was provided."
            )
        }

    else:

        result["simulation_result"] = {
            "status": "NOT_APPLICABLE",
            "message": (
                "No ngspice simulation configured for this domain."
            )
        }

    return result


# ============================================================
# 6. ENGINEER EXECUTION
# ============================================================

def execute():

    state = init_state()

    date_key = now().date().isoformat()

    if not state.get("tasks"):
        dispatch()
        state = init_state()

    tasks = state.get("tasks", [])

    if not tasks:
        return {
            "status": "NO_TASKS",
            "message": "No engineering tasks available."
        }

    execution_results = []

    for task in tasks:

        if task.get("status") == "COMPLETED":
            continue

        task["status"] = "RUNNING"
        task["execution_started_at"] = now().isoformat()

        save_state(state)

        analysis = analyze_task(task)

        task["ai_analysis"] = analysis["ai_analysis"]
        task["ai_status"] = analysis["ai_status"]

        task["simulation_result"] = (
            analysis["simulation_result"]
        )

        task["verification_result"] = (
            analysis["verification_result"]
        )

        task["verification_status"] = (
            analysis["verification_status"]
        )

        task["evidence"] = analysis["evidence"]

        task["status"] = "COMPLETED"
        task["execution_finished_at"] = now().isoformat()

        execution_results.append({
            "task_id": task.get("task_id"),
            "ai_status": task.get("ai_status"),
            "verification_status": task.get(
                "verification_status"
            )
        })

        save_state(state)

    state["last_execution"] = date_key

    state["history"].append({
        "date": date_key,
        "task_count": len(execution_results),
        "results": execution_results
    })

    save_state(state)

    review = build_manager_review(state)

    review_path = REPORTS / f"manager_review_{date_key}.md"

    review_path.write_text(
        review,
        encoding="utf-8"
    )

    engineer_report = render_engineer_report(state)

    engineer_path = REPORTS / f"engineer_report_{date_key}.md"

    engineer_path.write_text(
        engineer_report,
        encoding="utf-8"
    )

    dashboard_path = REPORTS / "dashboard.md"

    dashboard_path.write_text(
        render_dashboard(state),
        encoding="utf-8"
    )

    return {
        "status": "EXECUTION_COMPLETED",
        "date": date_key,
        "task_count": len(execution_results),
        "manager_review": str(review_path),
        "engineer_report": str(engineer_path),
        "dashboard": str(dashboard_path),
        "results": execution_results
    }


# ============================================================
# 7. MANAGER REVIEW
# ============================================================

def build_manager_review(state):

    project_summary = []

    for project in state.get("projects", []):

        score = risk_score(project)

        project_summary.append({
            "project": project.get("name"),
            "domain": project.get("domain"),
            "progress": project.get("progress"),
            "target_progress": project.get("target_progress"),
            "risk_score": score,
            "risk_level": lamp(score),
            "blockers": project.get("blockers", [])
        })

    task_summary = []

    for task in state.get("tasks", []):

        task_summary.append({
            "task_id": task.get("task_id"),
            "project": task.get("project_id"),
            "title": task.get("title"),
            "status": task.get("status"),
            "ai_status": task.get("ai_status"),
            "simulation_status": (
                task.get("simulation_result") or {}
            ).get("status", "NOT EXECUTED"),
            "verification_status": task.get(
                "verification_status",
                "NOT VERIFIED"
            )
        })

    fallback = f"""
MANAGER REVIEW

Project summary:
{json.dumps(project_summary, ensure_ascii=False, indent=2)}

Task summary:
{json.dumps(task_summary, ensure_ascii=False, indent=2)}

Review:
1. Identify high-risk projects.
2. Identify blocked tasks.
3. Identify failed or missing EDA evidence.
4. Recommend next engineering actions.
5. Do not mark unverified results as PASS.
"""

    try:
        response = manager_summary(
            fallback,
            fallback
        )

        if isinstance(response, tuple):
            summary = response[0]
        else:
            summary = response

        return str(summary)

    except Exception as exc:

        return (
            fallback
            + "\n\nManager API review failed: "
            + str(exc)
        )


# ============================================================
# 8. REPORT GENERATION
# ============================================================

def render_dispatch(state, tasks, date_key):

    lines = [
        "# Daily Manager Dispatch",
        "",
        f"Date: {date_key}",
        "",
        "## Project Risk",
        ""
    ]

    for project in state.get("projects", []):

        score = risk_score(project)

        lines.append(
            f"- {project.get('name')} "
            f"| Progress: {project.get('progress')}% "
            f"| Risk: {score} ({lamp(score)})"
        )

    lines.extend([
        "",
        "## Assigned Tasks",
        ""
    ])

    for task in tasks:

        lines.extend([
            f"### {task.get('task_id')} - {task.get('title')}",
            f"- Project: {task.get('project_name')}",
            f"- Domain: {task.get('domain')}",
            f"- Priority: {task.get('priority')}",
            f"- Estimated hours: {task.get('hours')}",
            f"- Objective: {task.get('objective')}",
            f"- Acceptance: {task.get('acceptance')}",
            f"- Simulation enabled: {task.get('simulation_enabled')}",
            ""
        ])

    return "\n".join(lines)


def render_engineer_report(state):

    date_key = now().date().isoformat()

    lines = [
        "# Daily Engineer Execution Report",
        "",
        f"Date: {date_key}",
        ""
    ]

    for task in state.get("tasks", []):

        simulation = task.get("simulation_result") or {}

        verification = task.get(
            "verification_result"
        ) or {}

        lines.extend([
            f"## {task.get('task_id')} - {task.get('title')}",
            "",
            f"- Project: {task.get('project_name')}",
            f"- Domain: {task.get('domain')}",
            f"- Task status: {task.get('status')}",
            f"- AI status: {task.get('ai_status', 'NOT EXECUTED')}",
            f"- EDA execution: {simulation.get('status', 'NOT EXECUTED')}",
            f"- Verification: {task.get('verification_status', 'NOT VERIFIED')}",
            "",
            "### Evidence",
            ""
        ])

        for item in task.get("evidence", []):
            lines.append(f"- {item}")

        lines.extend([
            "",
            "### AI Engineering Analysis",
            "",
            task.get("ai_analysis", "No analysis available."),
            "",
            "### Simulation Result",
            "",
            "```json",
            json.dumps(
                simulation,
                ensure_ascii=False,
                indent=2,
                default=str
            ),
            "```",
            "",
            "### Verification Result",
            "",
            "```json",
            json.dumps(
                verification,
                ensure_ascii=False,
                indent=2,
                default=str
            ),
            "```",
            "",
            "---",
            ""
        ])

    return "\n".join(lines)


def render_dashboard(state):

    lines = [
        "# IC Design Agent Dashboard",
        "",
        f"Last dispatch: {state.get('last_dispatch')}",
        f"Last execution: {state.get('last_execution')}",
        "",
        "## Project Status",
        ""
    ]

    for project in state.get("projects", []):

        score = risk_score(project)

        lines.extend([
            f"### {project.get('name')}",
            f"- Domain: {project.get('domain')}",
            f"- Deadline: {project.get('deadline')}",
            f"- Progress: {project.get('progress')}%",
            f"- Target: {project.get('target_progress')}%",
            f"- Risk: {score} ({lamp(score)})",
            f"- Blockers: {len(project.get('blockers', []))}",
            ""
        ])

    lines.extend([
        "## Daily Tasks",
        ""
    ])

    for task in state.get("tasks", []):

        simulation = task.get("simulation_result") or {}

        lines.append(
            f"- {task.get('task_id')} "
            f"| {task.get('title')} "
            f"| AI: {task.get('ai_status', 'NOT EXECUTED')} "
            f"| EDA: {simulation.get('status', 'NOT EXECUTED')} "
            f"| Verification: {task.get('verification_status', 'NOT VERIFIED')}"
        )

    return "\n".join(lines)


# ============================================================
# 9. STATUS COMMAND
# ============================================================

def status():

    state = init_state()

    result = {
        "last_dispatch": state.get("last_dispatch"),
        "last_execution": state.get("last_execution"),
        "projects": [],
        "tasks": []
    }

    for project in state.get("projects", []):

        score = risk_score(project)

        result["projects"].append({
            "id": project.get("id"),
            "name": project.get("name"),
            "domain": project.get("domain"),
            "progress": project.get("progress"),
            "target_progress": project.get("target_progress"),
            "risk_score": score,
            "risk_level": lamp(score),
            "blockers": project.get("blockers", [])
        })

    for task in state.get("tasks", []):

        simulation = task.get("simulation_result") or {}

        result["tasks"].append({
            "task_id": task.get("task_id"),
            "project_id": task.get("project_id"),
            "title": task.get("title"),
            "status": task.get("status"),
            "ai_status": task.get("ai_status", "NOT EXECUTED"),
            "eda_status": simulation.get(
                "status",
                "NOT EXECUTED"
            ),
            "verification_status": task.get(
                "verification_status",
                "NOT VERIFIED"
            )
        })

    return json.dumps(
        result,
        ensure_ascii=False,
        indent=2,
        default=str
    )


# ============================================================
# 10. SIMULATION / DEVELOPMENT MODE
# ============================================================

def simulate(days=5):
    """
    Management-only dry run.

    Does not call Groq.
    Does not execute ngspice.
    Does not create engineering verification evidence.
    """

    state = init_state()

    output = []

    for offset in range(days):

        simulated_date = (
            now().date()
        )

        output.append({
            "day": offset + 1,
            "projects": len(state.get("projects", [])),
            "available_tasks": sum(
                len(p.get("task_pool", []))
                for p in state.get("projects", [])
            ),
            "mode": "DRY_RUN"
        })

    return output
