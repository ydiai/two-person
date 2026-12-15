from .eda.ngspice_runner import run_ngspice
import json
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
    """
    載入 runtime state，並同步 projects.json 的專案定義。

    同步規則：
    - 更新 task_pool，讓新加入的 simulation_enabled / spice_netlist
      / simulation_specs / simulation_config 能在後續派工時生效。
    - 更新 name/domain/deadline/target_progress/unplanned_work_pct。
    - 保留 state.json 中的實際 progress、blockers、tasks、history。
    """

    project_definitions = load_json(PROJECT_PATH)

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
    state.setdefault("projects", [])
    state.setdefault("tasks", [])
    state.setdefault("history", [])

    definitions_by_id = {
        project.get("id"): project
        for project in project_definitions
        if project.get("id")
    }

    existing_ids = set()

    for project in state["projects"]:
        project_id = project.get("id")
        existing_ids.add(project_id)

        definition = definitions_by_id.get(project_id)
        if not definition:
            continue

        # task_pool 以 projects.json 為正式定義來源。
        project["task_pool"] = definition.get(
            "task_pool",
            project.get("task_pool", [])
        )

        # 更新靜態專案資訊，但不覆蓋 runtime progress / blockers。
        for key in (
            "name",
            "domain",
            "deadline",
            "target_progress",
            "unplanned_work_pct"
        ):
            if key in definition:
                project[key] = definition[key]

    # 將 projects.json 新增的專案加入 state。
    for definition in project_definitions:
        project_id = definition.get("id")
        if project_id and project_id not in existing_ids:
            state["projects"].append(definition.copy())

    save_json(STATE_PATH, state)
    return state


def risk_score(project):
    """專案風險評分，並非 EDA 驗證結果。"""

    days_left = max(
        (date.fromisoformat(project["deadline"]) - now().date()).days,
        0
