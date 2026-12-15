# ic_agent/engine.py
# ============================================================
# IC Design Agent - Engineering Execution Engine
#
# Domains:
#   Analog IC / Digital IC / PMIC / ASIC / RFIC
#
# Main commands:
#   python -m ic_agent daily
#   python -m ic_agent execute
#   python -m ic_agent status
#
# Engineering evidence levels:
#   AI_ANALYSIS       : AI-generated engineering analysis
#   SIMULATION       : EDA simulation was executed
#   VERIFIED         : Simulation metrics were parsed and checked
#   NOT_VERIFIED     : Insufficient evidence for verification
# ============================================================

from __future__ import annotations

import csv
import inspect
import json
import logging
import os
import re
import traceback

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


# ------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------

from .config import DATA, REPORTS

from .llm import call_groq, manager_summary

try:
    from .eda.ngspice_runner import run_ngspice
except ImportError:
    run_ngspice = None

try:
    from .eda.spice_parser import parse_ngspice_result
except ImportError:
    parse_ngspice_result = None

try:
    from .eda.ota_pvt_sweep import run_ota_pvt_sweep
except ImportError:
    run_ota_pvt_sweep = None


logger = logging.getLogger(__name__)

DATA = Path(DATA)
REPORTS = Path(REPORTS)

STATE_PATH = DATA / "state.json"
PROJECT_PATH = DATA / "projects.json"

TASKS_PER_DAY = int(os.getenv("TASKS_PER_DAY", "5"))

PRIORITY_ORDER = {
    "CRITICAL": 0,
    "URGENT": 0,
    "HIGH": 1,
    "MEDIUM": 2,
    "NORMAL": 3,
    "LOW": 4,
}

DOMAINS = [
    "Analog IC",
    "Digital IC",
    "PMIC",
    "ASIC",
    "RFIC",
]


# ------------------------------------------------------------
# BASIC UTILITIES
# ------------------------------------------------------------

def current_date() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")


def current_time() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_directories() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)


def read_json(path: Path, default: Any = None) -> Any:
    path = Path(path)

    if not path.exists():
        return default

    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        logger.exception("Failed to read JSON: %s", path)
        return default


def write_json(path: Path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = path.with_suffix(path.suffix + ".tmp")

    with temp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    temp_path.replace(path)


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_project_id(project: Dict[str, Any]) -> str:
    return (
        normalize_text(project.get("id"))
        or normalize_text(project.get("project_id"))
        or normalize_text(project.get("code"))
        or "UNKNOWN"
    )


def normalize_domain(project: Dict[str, Any]) -> str:
    return normalize_text(
        project.get("domain")
        or project.get("category")
        or "General IC"
    )


def normalize_task_id(task: Dict[str, Any]) -> str:
    return (
        normalize_text(task.get("id"))
        or normalize_text(task.get("task_id"))
        or "TASK-UNKNOWN"
    )


def normalize_tasks(project: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    projects.json supports both:
      "tasks": [...]
    and legacy:
      "task_pool": [...]
    """

    tasks = project.get("tasks")

    if not isinstance(tasks, list):
        tasks = project.get("task_pool")

    if not isinstance(tasks, list):
        return []

    result = []

    for task in tasks:
        if not isinstance(task, dict):
            continue

        result.append(dict(task))

    return result


# ------------------------------------------------------------
# STATE MANAGEMENT
# ------------------------------------------------------------

def empty_state() -> Dict[str, Any]:
    return {
        "version": 3,
        "updated_at": current_time(),
        "last_dispatch": None,
        "projects": {},
        "task_pool": [],
        "daily_tasks": [],
        "execution_history": [],
        "manager_reviews": [],
    }


def load_state() -> Dict[str, Any]:
    ensure_directories()

    state = read_json(STATE_PATH, default=None)

    if not isinstance(state, dict):
        state = empty_state()

    state.setdefault("version", 3)
    state.setdefault("last_dispatch", None)
    state.setdefault("projects", {})
    state.setdefault("task_pool", [])
    state.setdefault("daily_tasks", [])
    state.setdefault("execution_history", [])
    state.setdefault("manager_reviews", [])

    if not isinstance(state["projects"], dict):
        state["projects"] = {}

    if not isinstance(state["task_pool"], list):
        state["task_pool"] = []

    if not isinstance(state["daily_tasks"], list):
        state["daily_tasks"] = []

    return state


def save_state(state: Dict[str, Any]) -> None:
    state["updated_at"] = current_time()
    write_json(STATE_PATH, state)


def load_project_definitions() -> List[Dict[str, Any]]:
    raw = read_json(PROJECT_PATH, default=[])

    if isinstance(raw, list):
        return [p for p in raw if isinstance(p, dict)]

    if isinstance(raw, dict):
        projects = raw.get("projects", [])
        if isinstance(projects, list):
            return [p for p in projects if isinstance(p, dict)]

    return []


def init_state() -> Dict[str, Any]:
    """
    Synchronize projects.json into state.json.

    Important:
      - Supports projects.json "tasks" and "task_pool".
      - Does not overwrite runtime progress.
      - Does not overwrite runtime blockers.
      - Refreshes project/task definitions.
    """

    state = load_state()
    definitions = load_project_definitions()

    existing_projects = state.get("projects", {})
    normalized_projects = {}
    normalized_task_pool = []

    # 保留舊任務的執行狀態與歷史資訊
    old_task_runtime = {
        normalize_task_id(task): task
        for task in state.get("task_pool", [])
        if isinstance(task, dict)
    }

    for definition in definitions:
        project_id = normalize_project_id(definition)

        if project_id == "UNKNOWN":
            continue

        old_runtime = existing_projects.get(project_id, {})

        if not isinstance(old_runtime, dict):
            old_runtime = {}

        project = dict(old_runtime)

        # Refresh static metadata from projects.json.
        for key in (
            "id",
            "name",
            "domain",
            "deadline",
            "description",
            "owner",
            "target_progress",
            "unplanned_work_pct",
        ):
            if key in definition:
                project[key] = definition[key]

        project["id"] = project_id
        project["name"] = definition.get(
            "name",
            project.get("name", project_id),
        )
        project["domain"] = normalize_domain(definition)

        # Preserve runtime progress.
        if "progress" not in project:
            project["progress"] = safe_int(
                definition.get("progress", 0)
            )

        # Preserve runtime blockers.
        if "blockers" not in project:
            project["blockers"] = definition.get("blockers", [])

        if not isinstance(project["blockers"], list):
            project["blockers"] = []

        project_tasks = normalize_tasks(definition)

        project["task_pool"] = project_tasks
        normalized_projects[project_id] = project

        for task_definition in project_tasks:
            task = dict(task_definition)

            task_id = normalize_task_id(task)

            # 讀取舊任務 runtime 資訊
            old_task = old_task_runtime.get(task_id, {})

            # 先保留原始任務定義，再合併 runtime 狀態
            task["id"] = task_id
            task["project_id"] = project_id
            task["project_name"] = project["name"]
            task["domain"] = project["domain"]

            # 保留任務執行狀態
            task["status"] = old_task.get(
                "status",
                task.get("status", "PENDING"),
            )

            # 保留上次執行結果
            for key in (
                "last_execution_at",
                "last_execution_status",
                "last_execution_result",
            ):
                if key in old_task:
                    task[key] = old_task[key]

            task.setdefault("priority", "MEDIUM")
            task.setdefault("hours", 2)

            normalized_task_pool.append(task)

    # Preserve projects already present in runtime state but not
    # currently listed in projects.json.
    for project_id, old_project in existing_projects.items():
        if project_id not in normalized_projects:
            normalized_projects[project_id] = old_project

    state["projects"] = normalized_projects
    state["task_pool"] = normalized_task_pool

    save_state(state)

    return state


# ------------------------------------------------------------
# TASK PRIORITY AND RISK
# ------------------------------------------------------------

def priority_value(priority: Any) -> int:
    key = normalize_text(priority).upper()
    return PRIORITY_ORDER.get(key, 3)


def risk_score(project: Dict[str, Any]) -> int:
    """
    Project risk score: 0-100.

    This is a scheduling heuristic, not a signoff result.
    """

    score = 0

    progress = safe_float(project.get("progress", 0))
    target = safe_float(project.get("target_progress", 0))
    unplanned = safe_float(project.get("unplanned_work_pct", 0))

    if target > progress:
        gap = target - progress
        score += min(30, int(gap * 1.2))

    score += min(30, int(unplanned * 0.4))

    blockers = project.get("blockers", [])

    if isinstance(blockers, list):
        score += min(30, len(blockers) * 10)

    deadline = normalize_text(project.get("deadline"))

    if deadline:
        try:
            days_left = (
                datetime.strptime(deadline, "%Y-%m-%d").date()
                - datetime.now().date()
            ).days

            if days_left < 0:
                score += 20
            elif days_left <= 7:
                score += 15
            elif days_left <= 14:
                score += 10
            elif days_left <= 30:
                score += 5

        except ValueError:
            pass

    return min(100, score)


def task_is_pvt_sweep(task: Dict[str, Any]) -> bool:
    mode = normalize_text(
        task.get("simulation_mode")
    ).upper()

    enabled = task.get("simulation_enabled", False)

    return (
        enabled is True
        and mode == "PVT_SWEEP"
    )


def task_is_pending(task: Dict[str, Any]) -> bool:
    status = normalize_text(
        task.get("status", "PENDING")
    ).upper()

    return status not in {
        "COMPLETED",
        "CANCELLED",
        "CLOSED",
        "DONE",
    }


def choose_tasks(
    state: Dict[str, Any],
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Select daily tasks.

    PVT_SWEEP tasks are reserved first when enabled.
    Remaining slots are filled by project risk and task priority.
    """

    if limit is None:
        limit = TASKS_PER_DAY

    task_pool = state.get("task_pool", [])
    projects = state.get("projects", {})

    candidates = []

    for original in task_pool:
        if not isinstance(original, dict):
            continue

        if not task_is_pending(original):
            continue

        task = dict(original)

        project_id = normalize_text(task.get("project_id"))
        project = projects.get(project_id, {})

        task["_project_risk"] = risk_score(project)
        task["_priority_rank"] = priority_value(
            task.get("priority")
        )

        candidates.append(task)

    # Enabled PVT sweep tasks are explicitly prioritized.
    pvt_tasks = [
        task for task in candidates
        if task_is_pvt_sweep(task)
    ]

    normal_tasks = [
        task for task in candidates
        if not task_is_pvt_sweep(task)
    ]

    sort_key = lambda t: (
        -t.get("_project_risk", 0),
        t.get("_priority_rank", 3),
        safe_int(t.get("hours", 2), 2),
        normalize_task_id(t),
    )

    pvt_tasks.sort(key=sort_key)
    normal_tasks.sort(key=sort_key)

    selected = []

    for task in pvt_tasks:
        if len(selected) >= limit:
            break
        selected.append(task)

    for task in normal_tasks:
        if len(selected) >= limit:
            break
        selected.append(task)

    # Remove internal scheduling fields and copy simulation settings.
    result = []

    for task in selected:
        clean = {
            key: value
            for key, value in task.items()
            if not key.startswith("_")
        }

        for key in (
            "simulation_enabled",
            "simulation_mode",
            "simulation_config",
            "simulation_specs",
            "spice_netlist",
        ):
            if key in task:
                clean[key] = task[key]

        result.append(clean)

    return result


# ------------------------------------------------------------
# AI ENGINEERING ANALYSIS
# ------------------------------------------------------------

def build_engineer_prompt(
    task: Dict[str, Any],
    project: Dict[str, Any],
) -> str:
    return f"""
You are a senior IC design engineer.

Analyze the engineering task below.

PROJECT
-------
Project ID: {project.get("id", "")}
Project: {project.get("name", "")}
Domain: {project.get("domain", "")}
Deadline: {project.get("deadline", "")}

TASK
----
Task ID: {task.get("id", "")}
Title: {task.get("title", "")}
Objective: {task.get("objective", "")}
Acceptance criteria: {task.get("acceptance", "")}
Technical context: {task.get("technical_context", "")}

ENGINEERING REQUIREMENTS
------------------------
1. Explain the engineering problem.
2. Identify the relevant design equations and assumptions.
3. Identify likely failure mechanisms.
4. Recommend a practical engineering workflow.
5. List required simulation or measurement evidence.
6. Identify missing design inputs.
7. Do not fabricate simulation results.
8. Clearly distinguish assumptions from verified facts.
9. If no PDK, netlist, testbench, or measured data is supplied,
   explicitly state that silicon-level verification is unavailable.

Return a structured engineering report with:
- Executive Summary
- Engineering Analysis
- Design Risks
- Recommended Actions
- Required Verification Evidence
- Missing Inputs
- Conclusion
""".strip()


def run_ai_analysis(
    task: Dict[str, Any],
    project: Dict[str, Any],
) -> Dict[str, Any]:
    prompt = build_engineer_prompt(task, project)

    try:
        response = call_groq(prompt)

        if isinstance(response, dict):
            content = (
                response.get("content")
                or response.get("text")
                or str(response)
            )
        else:
            content = str(response)

        return {
            "status": "COMPLETED",
            "provider": "GROQ",
            "content": content,
            "evidence_level": "AI_ANALYSIS",
            "timestamp": current_time(),
            "error": None,
        }

    except Exception as exc:
        logger.exception(
            "Groq analysis failed for task %s",
            task.get("id"),
        )

        return {
            "status": "FAILED",
            "provider": "NONE",
            "content": (
                "AI analysis unavailable. "
                "No AI-generated engineering conclusion is claimed."
            ),
            "evidence_level": "NOT_VERIFIED",
            "timestamp": current_time(),
            "error": str(exc),
        }


# ------------------------------------------------------------
# NGSPICE SIMULATION
# ------------------------------------------------------------

def invoke_ngspice(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    Invoke the project's ngspice_runner.

    Expected preferred interface:
        run_ngspice(task)

    The adapter also supports common keyword-based interfaces.
    """

    if run_ngspice is None:
        return {
            "status": "NOT_AVAILABLE",
            "error": "ngspice_runner.run_ngspice is unavailable.",
        }

    try:
        signature = inspect.signature(run_ngspice)
        parameters = signature.parameters

        # Preferred interface: a task dictionary.
        if len(parameters) == 1:
            parameter = next(iter(parameters.values()))

            if parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ):
                return run_ngspice(task)

        available = {
            "task": task,
            "netlist": task.get("spice_netlist"),
            "spice_netlist": task.get("spice_netlist"),
            "netlist_path": task.get("spice_netlist"),
            "output_dir": str(
                REPORTS / "simulations" / normalize_task_id(task)
            ),
            "task_id": normalize_task_id(task),
        }

        kwargs = {}

        for name, parameter in parameters.items():
            if name in available:
                kwargs[name] = available[name]
            elif parameter.default is inspect.Parameter.empty:
                raise TypeError(
                    "Unsupported required ngspice_runner parameter: "
                    f"{name}"
                )

        return run_ngspice(**kwargs)

    except Exception as exc:
        logger.exception(
            "ngspice execution failed for task %s",
            task.get("id"),
        )

        return {
            "status": "FAILED",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }


def run_single_simulation(
    task: Dict[str, Any],
) -> Dict[str, Any]:
    netlist = normalize_text(task.get("spice_netlist"))

    if not netlist:
        return {
            "status": "NOT_CONFIGURED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "message": (
                "No SPICE netlist configured. "
                "Simulation was not executed."
            ),
        }

    simulation_result = invoke_ngspice(task)

    if not isinstance(simulation_result, dict):
        simulation_result = {
            "status": "UNKNOWN",
            "raw_result": str(simulation_result),
        }

    if normalize_text(
        simulation_result.get("status")
    ).upper() not in {"EXECUTED", "SUCCESS", "COMPLETED"}:
        return {
            "status": "FAILED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "simulation_result": simulation_result,
            "message": "ngspice did not report a successful execution.",
        }

    if parse_ngspice_result is None:
        return {
            "status": "EXECUTED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "SIMULATION",
            "simulation_result": simulation_result,
            "message": (
                "Simulation executed, but the result parser "
                "is unavailable. Metrics were not verified."
            ),
        }

    try:
        parsed = parse_ngspice_result(
            simulation_result,
            task.get("simulation_specs", {}),
        )

        if not isinstance(parsed, dict):
            parsed = {
                "status": "UNKNOWN",
                "raw_result": str(parsed),
            }

        overall = normalize_text(
            parsed.get("overall_status")
            or parsed.get("status")
        ).upper()

        if overall == "PASS":
            evidence = "VERIFIED"
        elif overall == "FAIL":
            evidence = "VERIFIED"
        else:
            overall = "NOT_VERIFIED"
            evidence = "SIMULATION"

        return {
            "status": parsed.get("status", "PARSED"),
            "overall_status": overall,
            "evidence_level": evidence,
            "simulation_result": simulation_result,
            "parsed_result": parsed,
            "metrics": parsed.get("metrics", {}),
            "verification": parsed.get("verification", {}),
            "errors": parsed.get("errors", []),
        }

    except Exception as exc:
        logger.exception("SPICE result parsing failed")

        return {
            "status": "PARSE_FAILED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "SIMULATION",
            "simulation_result": simulation_result,
            "error": str(exc),
        }


# ------------------------------------------------------------
# OTA PVT SWEEP
# ------------------------------------------------------------

def resolve_pvt_config_path(
    task: Dict[str, Any],
) -> Optional[Path]:
    config_value = task.get("simulation_config")

    if isinstance(config_value, dict):
        config_value = (
            config_value.get("config_path")
            or config_value.get("path")
        )

    if not config_value:
        return None

    path = Path(str(config_value))

    if not path.is_absolute():
        # Project config paths are relative to repository root.
        path = Path.cwd() / path

    return path


def run_pvt_sweep(
    task: Dict[str, Any],
) -> Dict[str, Any]:
    if run_ota_pvt_sweep is None:
        return {
            "status": "NOT_AVAILABLE",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "message": "ota_pvt_sweep module is unavailable.",
        }

    config_path = resolve_pvt_config_path(task)

    if config_path is None:
        return {
            "status": "NOT_CONFIGURED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "message": "PVT sweep config_path is missing.",
        }

    if not config_path.exists():
        return {
            "status": "CONFIG_NOT_FOUND",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "config_path": str(config_path),
            "message": "PVT sweep configuration file does not exist.",
        }

    try:
        result = run_ota_pvt_sweep(str(config_path))

        if not isinstance(result, dict):
            return {
                "status": "UNKNOWN",
                "overall_status": "NOT_VERIFIED",
                "evidence_level": "NOT_VERIFIED",
                "raw_result": str(result),
            }

        overall = normalize_text(
            result.get("overall_status")
            or result.get("status")
        ).upper()

        if overall not in {"PASS", "FAIL"}:
            overall = "NOT_VERIFIED"

        evidence = (
            "VERIFIED"
            if overall in {"PASS", "FAIL"}
            else "SIMULATION"
        )

        return {
            **result,
            "status": result.get("status", overall),
            "overall_status": overall,
            "evidence_level": evidence,
            "config_path": str(config_path),
        }

    except Exception as exc:
        logger.exception("OTA PVT sweep failed")

        return {
            "status": "FAILED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "config_path": str(config_path),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }


# ------------------------------------------------------------
# TASK EXECUTION
# ------------------------------------------------------------

def analyze_task(
    task: Dict[str, Any],
    project: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Execute one engineering task:
      1. AI analysis
      2. Optional EDA simulation
      3. Optional result parsing and verification
    """

    ai_result = run_ai_analysis(task, project)

    simulation_result = None

    simulation_enabled = (
        task.get("simulation_enabled") is True
    )

    simulation_mode = normalize_text(
        task.get("simulation_mode", "SINGLE")
    ).upper()

    domain = normalize_domain(project)

    if simulation_enabled:
        if domain == "Analog IC" and simulation_mode == "PVT_SWEEP":
            simulation_result = run_pvt_sweep(task)

        elif domain == "Analog IC":
            simulation_result = run_single_simulation(task)

        else:
            simulation_result = {
                "status": "NOT_SUPPORTED",
                "overall_status": "NOT_VERIFIED",
                "evidence_level": "NOT_VERIFIED",
                "message": (
                    "This engine currently only integrates "
                    "ngspice simulation for Analog IC tasks."
                ),
            }

    else:
        simulation_result = {
            "status": "NOT_ENABLED",
            "overall_status": "NOT_VERIFIED",
            "evidence_level": "NOT_VERIFIED",
            "message": (
                "Simulation is disabled. "
                "Only AI engineering analysis was performed."
            ),
        }

    return {
        "task_id": normalize_task_id(task),
        "project_id": normalize_text(task.get("project_id")),
        "domain": domain,
        "ai_analysis": ai_result,
        "simulation_result": simulation_result,
        "execution_timestamp": current_time(),
    }


# ------------------------------------------------------------
# MANAGER REVIEW
# ------------------------------------------------------------

def build_manager_review(
    execution_results: List[Dict[str, Any]],
    state: Dict[str, Any],
) -> Dict[str, Any]:
    lines = []

    for result in execution_results:
        task_id = result.get("task_id", "UNKNOWN")
        project_id = result.get("project_id", "UNKNOWN")

        ai = result.get("ai_analysis", {})
        sim = result.get("simulation_result", {})

        sim_status = normalize_text(
            sim.get("overall_status")
            or sim.get("status")
            or "NOT_VERIFIED"
        ).upper()

        lines.append(
            f"""
Task: {task_id}
Project: {project_id}
Domain: {result.get("domain", "")}
AI status: {ai.get("status", "UNKNOWN")}
Simulation status: {sim_status}
Evidence level: {sim.get("evidence_level", "NOT_VERIFIED")}
AI analysis:
{ai.get("content", "")}
Simulation details:
{json.dumps(sim, ensure_ascii=False, default=str)}
""".strip()
        )

    project_risks = []

    for project_id, project in state.get("projects", {}).items():
        project_risks.append({
            "project_id": project_id,
            "name": project.get("name"),
            "domain": project.get("domain"),
            "risk_score": risk_score(project),
            "progress": project.get("progress", 0),
            "target_progress": project.get("target_progress", 0),
            "blockers": project.get("blockers", []),
        })

    prompt = f"""
You are the IC Design Manager Agent.

Review today's engineering execution.

ENGINEER RESULTS
================
{chr(10).join(lines)}

PROJECT RISK SUMMARY
====================
{json.dumps(project_risks, ensure_ascii=False, indent=2)}

Review requirements:
1. Identify critical engineering risks.
2. Identify missing verification evidence.
3. Distinguish AI analysis from actual EDA simulation.
4. Do not claim silicon validation without silicon data.
5. Identify tasks that failed or remain NOT_VERIFIED.
6. Recommend next engineering actions.
7. Identify schedule risks and blockers.
8. Give a concise management conclusion.

Output:
- Executive Summary
- Critical Risks
- Verification Review
- Schedule Review
- Required Actions
- Manager Decision
""".strip()

    try:
        # Current llm.py interface:
        # manager_summary(prompt) -> string
        summary = manager_summary(prompt)

        if isinstance(summary, tuple):
            summary = summary[0]

        return {
            "status": "COMPLETED",
            "provider": "GROQ_OR_CONFIGURED_PROVIDER",
            "summary": str(summary),
            "timestamp": current_time(),
        }

    except Exception as exc:
        logger.exception("Manager summary failed")

        return {
            "status": "FAILED",
            "provider": "LOCAL_FALLBACK",
            "summary": (
                "Manager AI review failed.\n"
                "Please review the engineer reports and simulation "
                "results manually.\n"
                f"Error: {exc}"
            ),
            "timestamp": current_time(),
            "error": str(exc),
        }


# ------------------------------------------------------------
# REPORT GENERATION
# ------------------------------------------------------------

def simulation_status(result: Dict[str, Any]) -> str:
    sim = result.get("simulation_result") or {}

    return normalize_text(
        sim.get("overall_status")
        or sim.get("status")
        or "NOT_VERIFIED"
    ).upper()


def render_engineer_report(
    execution_results: List[Dict[str, Any]],
    manager_review: Dict[str, Any],
) -> str:
    lines = [
        "# IC Design Agent - Daily Engineer Execution",
        "",
        f"- Date: {current_date()}",
        f"- Generated: {current_time()}",
        f"- Tasks executed: {len(execution_results)}",
        "",
        "## Evidence Classification",
        "",
        "- AI_ANALYSIS: AI-generated engineering analysis.",
        "- SIMULATION: EDA simulation was executed.",
        "- VERIFIED: Simulation metrics were parsed and checked.",
        "- NOT_VERIFIED: Verification evidence is incomplete.",
        "",
        "---",
        "",
    ]

    for result in execution_results:
        task_id = result.get("task_id", "UNKNOWN")
        project_id = result.get("project_id", "UNKNOWN")
        domain = result.get("domain", "UNKNOWN")

        ai = result.get("ai_analysis", {})
        sim = result.get("simulation_result") or {}

        lines.extend([
            f"## Task {task_id}",
            "",
            f"- Project: {project_id}",
            f"- Domain: {domain}",
            f"- AI status: {ai.get('status', 'UNKNOWN')}",
            f"- AI provider: {ai.get('provider', 'UNKNOWN')}",
            f"- Simulation status: {simulation_status(result)}",
            f"- Evidence level: {sim.get('evidence_level', 'NOT_VERIFIED')}",
            "",
            "### AI Engineering Analysis",
            "",
            normalize_text(ai.get("content")) or "No AI analysis.",
            "",
            "### Simulation Result",
            "",
            "```json",
            json.dumps(sim, ensure_ascii=False, indent=2, default=str),
            "```",
            "",
            "---",
            "",
        ])

    lines.extend([
        "## Manager Review",
        "",
        normalize_text(manager_review.get("summary"))
        or "Manager review unavailable.",
        "",
    ])

    return "\n".join(lines)


def render_dashboard(state: Dict[str, Any]) -> str:
    projects = state.get("projects", {})

    lines = [
        "# IC Design Agent Dashboard",
        "",
        f"- Updated: {current_time()}",
        f"- Last dispatch: {state.get('last_dispatch')}",
        f"- Projects: {len(projects)}",
        "",
        "| Project | Domain | Progress | Target | Risk | Blockers |",
        "|---|---|---:|---:|---:|---:|",
    ]

    for project_id, project in projects.items():
        blockers = project.get("blockers", [])

        if not isinstance(blockers, list):
            blockers = []

        lines.append(
            "| {name} | {domain} | {progress}% | {target}% | "
            "{risk}/100 | {blockers} |".format(
                name=project.get("name", project_id),
                domain=project.get("domain", ""),
                progress=safe_int(project.get("progress", 0)),
                target=safe_int(project.get("target_progress", 0)),
                risk=risk_score(project),
                blockers=len(blockers),
            )
        )

    lines.extend([
        "",
        "## Current Daily Tasks",
        "",
    ])

    for task in state.get("daily_tasks", []):
        lines.append(
            "- [{status}] {task_id}: {title} ({domain})".format(
                status=task.get("status", "PENDING"),
                task_id=task.get("id", ""),
                title=task.get("title", ""),
                domain=task.get("domain", ""),
            )
        )

    return "\n".join(lines)


def write_daily_reports(
    execution_results: List[Dict[str, Any]],
    manager_review: Dict[str, Any],
    state: Dict[str, Any],
) -> None:
    ensure_directories()

    date_tag = current_date()

    engineer_report = render_engineer_report(
        execution_results,
        manager_review,
    )

    dashboard = render_dashboard(state)

    (REPORTS / f"engineer_execution_{date_tag}.md").write_text(
        engineer_report,
        encoding="utf-8",
    )

    (REPORTS / f"dashboard_{date_tag}.md").write_text(
        dashboard,
        encoding="utf-8",
    )

    # Stable latest copies for downstream workflows.
    (REPORTS / "latest_engineer_execution.md").write_text(
        engineer_report,
        encoding="utf-8",
    )

    (REPORTS / "latest_dashboard.md").write_text(
        dashboard,
        encoding="utf-8",
    )

    write_json(
        REPORTS / f"execution_{date_tag}.json",
        {
            "date": date_tag,
            "execution_results": execution_results,
            "manager_review": manager_review,
        },
    )


# ------------------------------------------------------------
# DAILY DISPATCH
# ------------------------------------------------------------

def dispatch(force: bool = False) -> Dict[str, Any]:
    """
    Daily Manager Agent dispatch.

    By default, only one dispatch is generated per calendar day.
    Use force=True to regenerate today's dispatch.
    """

    state = init_state()
    today = current_date()

    if (
        not force
        and state.get("last_dispatch") == today
        and state.get("daily_tasks")
    ):
        return {
            "status": "ALREADY_DISPATCHED",
            "date": today,
            "tasks": state["daily_tasks"],
            "message": "Today's task dispatch already exists.",
        }

    selected_tasks = choose_tasks(state)

    for task in selected_tasks:
        task["status"] = "DISPATCHED"
        task["dispatched_at"] = current_time()

    state["daily_tasks"] = selected_tasks
    state["last_dispatch"] = today

    dispatch_record = {
        "date": today,
        "timestamp": current_time(),
        "task_count": len(selected_tasks),
        "tasks": selected_tasks,
    }

    state.setdefault("dispatch_history", [])
    state["dispatch_history"].append(dispatch_record)

    save_state(state)

    ensure_directories()

    dispatch_lines = [
        "# IC Design Agent - Daily Manager Dispatch",
        "",
        f"- Date: {today}",
        f"- Tasks selected: {len(selected_tasks)}",
        "",
    ]

    for task in selected_tasks:
        dispatch_lines.extend([
            f"## {task.get('id')} - {task.get('title', '')}",
            "",
            f"- Project: {task.get('project_id')}",
            f"- Domain: {task.get('domain')}",
            f"- Priority: {task.get('priority')}",
            f"- Simulation enabled: {task.get('simulation_enabled', False)}",
            f"- Simulation mode: {task.get('simulation_mode', 'SINGLE')}",
            f"- Objective: {task.get('objective', '')}",
            f"- Acceptance: {task.get('acceptance', '')}",
            "",
        ])

    (REPORTS / f"manager_dispatch_{today}.md").write_text(
        "\n".join(dispatch_lines),
        encoding="utf-8",
    )

    return {
        "status": "DISPATCHED",
        "date": today,
        "tasks": selected_tasks,
        "task_count": len(selected_tasks),
    }


# ------------------------------------------------------------
# DAILY ENGINEER EXECUTION
# ------------------------------------------------------------

def update_task_runtime_status(
    state: Dict[str, Any],
    task_id: str,
    status: str,
    execution_result: Optional[Dict[str, Any]] = None,
) -> None:
    for task in state.get("task_pool", []):
        if normalize_task_id(task) == task_id:
            task["status"] = status
            task["last_execution_at"] = current_time()

            if execution_result is not None:
                task["last_execution_status"] = (
                    simulation_status(execution_result)
                )

    for task in state.get("daily_tasks", []):
        if normalize_task_id(task) == task_id:
            task["status"] = status
            task["last_execution_at"] = current_time()


def execute() -> Dict[str, Any]:
    """
    Execute today's dispatched engineering tasks.

    A task's workflow status COMPLETED means the execution process
    finished. It does NOT automatically mean engineering acceptance
    criteria passed.
    """

    state = init_state()

    daily_tasks = state.get("daily_tasks", [])

    if not daily_tasks:
        dispatch_result = dispatch()

        if dispatch_result.get("status") not in {
            "DISPATCHED",
            "ALREADY_DISPATCHED",
        }:
            return dispatch_result

        state = load_state()
        daily_tasks = state.get("daily_tasks", [])

    if not daily_tasks:
        return {
            "status": "NO_TASKS",
            "message": "No tasks available for execution.",
        }

    execution_results = []

    for task in daily_tasks:
        task_id = normalize_task_id(task)
        project_id = normalize_text(task.get("project_id"))

        project = state.get("projects", {}).get(
            project_id,
            {
                "id": project_id,
                "name": task.get("project_name", project_id),
                "domain": task.get("domain", ""),
            },
        )

        logger.info(
            "Executing task %s - %s",
            task_id,
            task.get("title", ""),
        )

        try:
            result = analyze_task(task, project)

            # Execution process completed; verification is separate.
            result["workflow_status"] = "COMPLETED"

            update_task_runtime_status(
                state,
                task_id,
                "COMPLETED",
                result,
            )

        except Exception as exc:
            logger.exception("Task execution failed: %s", task_id)

            result = {
                "task_id": task_id,
                "project_id": project_id,
                "domain": task.get("domain"),
                "workflow_status": "FAILED",
                "ai_analysis": {
                    "status": "FAILED",
                    "content": "",
                },
                "simulation_result": {
                    "status": "FAILED",
                    "overall_status": "NOT_VERIFIED",
                    "evidence_level": "NOT_VERIFIED",
                    "error": str(exc),
                },
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "execution_timestamp": current_time(),
            }

            update_task_runtime_status(
                state,
                task_id,
                "FAILED",
                result,
            )

        execution_results.append(result)

    manager_review = build_manager_review(
        execution_results,
        state,
    )

    state.setdefault("execution_history", [])

    execution_record = {
        "date": current_date(),
        "timestamp": current_time(),
        "task_count": len(execution_results),
        "execution_results": execution_results,
        "manager_review": manager_review,
    }

    state["execution_history"].append(execution_record)

    state.setdefault("manager_reviews", [])
    state["manager_reviews"].append(manager_review)

    # Keep history from growing indefinitely.
    state["execution_history"] = state["execution_history"][-90:]
    state["manager_reviews"] = state["manager_reviews"][-90:]

    write_daily_reports(
        execution_results,
        manager_review,
        state,
    )

    save_state(state)

    return {
        "status": "COMPLETED",
        "date": current_date(),
        "task_count": len(execution_results),
        "execution_results": execution_results,
        "manager_review": manager_review,
    }


# ------------------------------------------------------------
# STATUS
# ------------------------------------------------------------

def status() -> Dict[str, Any]:
    state = init_state()

    projects = state.get("projects", {})
    tasks = state.get("task_pool", [])

    task_counts = {
        "PENDING": 0,
        "DISPATCHED": 0,
        "COMPLETED": 0,
        "FAILED": 0,
        "OTHER": 0,
    }

    for task in tasks:
        task_status = normalize_text(
            task.get("status", "PENDING")
        ).upper()

        if task_status in task_counts:
            task_counts[task_status] += 1
        else:
            task_counts["OTHER"] += 1

    project_summary = []

    for project_id, project in projects.items():
        project_summary.append({
            "id": project_id,
            "name": project.get("name"),
            "domain": project.get("domain"),
            "progress": project.get("progress", 0),
            "target_progress": project.get("target_progress", 0),
            "risk_score": risk_score(project),
            "blockers": project.get("blockers", []),
        })

    result = {
        "date": current_date(),
        "last_dispatch": state.get("last_dispatch"),
        "project_count": len(projects),
        "task_count": len(tasks),
        "task_status": task_counts,
        "projects": project_summary,
        "daily_tasks": state.get("daily_tasks", []),
    }

    ensure_directories()

    (REPORTS / "status.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return result


# ------------------------------------------------------------
# SIMULATION / DIAGNOSTIC COMMAND
# ------------------------------------------------------------

def simulate(task_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Run simulation for one configured task.

    If task_id is omitted, the first simulation-enabled task is used.
    """

    state = init_state()

    candidates = [
        task for task in state.get("task_pool", [])
        if task.get("simulation_enabled") is True
    ]

    if task_id:
        candidates = [
            task for task in candidates
            if normalize_task_id(task) == task_id
        ]

    if not candidates:
        return {
            "status": "NO_SIMULATION_TASK",
            "message": "No enabled simulation task was found.",
        }

    task = candidates[0]
    project_id = normalize_text(task.get("project_id"))

    project = state.get("projects", {}).get(project_id, {})

    result = analyze_task(task, project)

    return {
        "status": "COMPLETED",
        "task_id": normalize_task_id(task),
        "result": result,
    }


# ------------------------------------------------------------
# COMPATIBILITY ALIASES
# ------------------------------------------------------------

# Supports different __main__.py versions.

def run_daily() -> Dict[str, Any]:
    return dispatch()


def run_execute() -> Dict[str, Any]:
    return execute()


def show_status() -> Dict[str, Any]:
    return status()


# ------------------------------------------------------------
# COMMAND-LINE OUTPUT HELPERS
# ------------------------------------------------------------

def print_dispatch_result(result: Dict[str, Any]) -> None:
    print("=" * 65)
    print("IC DESIGN AGENT - MANAGER DISPATCH")
    print("=" * 65)
    print("Status:", result.get("status"))
    print("Date:", result.get("date"))
    print("Tasks:", result.get("task_count", len(result.get("tasks", []))))

    for task in result.get("tasks", []):
        print(
            "-",
            task.get("id"),
            "|",
            task.get("domain"),
            "|",
            task.get("title"),
        )


def print_execution_result(result: Dict[str, Any]) -> None:
    print("=" * 65)
    print("IC DESIGN AGENT - ENGINEER EXECUTION")
    print("=" * 65)
    print("Status:", result.get("status"))
    print("Tasks:", result.get("task_count", 0))

    for item in result.get("execution_results", []):
        print(
            "-",
            item.get("task_id"),
            "| Workflow:",
            item.get("workflow_status"),
            "| Verification:",
            simulation_status(item),
        )


def print_status_result(result: Dict[str, Any]) -> None:
    print("=" * 65)
    print("IC DESIGN AGENT - STATUS")
    print("=" * 65)
    print("Date:", result.get("date"))
    print("Projects:", result.get("project_count"))
    print("Tasks:", result.get("task_count"))
    print("Task status:", result.get("task_status"))

    for project in result.get("projects", []):
        print(
            "-",
            project.get("id"),
            "|",
            project.get("domain"),
            "| Progress:",
            project.get("progress"),
            "| Risk:",
            project.get("risk_score"),
        )


# ------------------------------------------------------------
# MODULE ENTRY HELPERS
# ------------------------------------------------------------

def main_daily() -> None:
    print_dispatch_result(dispatch())


def main_execute() -> None:
    print_execution_result(execute())


def main_status() -> None:
    print_status_result(status())
