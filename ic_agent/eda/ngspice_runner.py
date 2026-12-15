# ic_agent/eda/ngspice_runner.py

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EDA_DIR = ROOT / "reports" / "eda" / "ngspice"


def detect_ngspice():
    """確認環境是否已安裝 ngspice。"""

    executable = shutil.which("ngspice")

    if not executable:
        return {
            "available": False,
            "executable": None,
            "message": "ngspice executable not found."
        }

    return {
        "available": True,
        "executable": executable,
        "message": "ngspice is available."
    }


def detect_analysis_types(netlist):
    """辨識 Netlist 中宣告的分析類型。"""

    text = netlist.lower()

    checks = {
        "OPERATING_POINT": [".op"],
        "DC_SWEEP": [".dc"],
        "AC_ANALYSIS": [".ac"],
        "TRANSIENT": [".tran"],
        "NOISE": [".noise"]
    }

    found = []

    for analysis, directives in checks.items():
        for directive in directives:
            if directive in text:
                found.append(analysis)
                break

    return found


def run_ngspice(
    netlist,
    task_id="unknown",
    timeout=120
):
    """
    執行 ngspice batch simulation。

    注意：
    1. 只執行明確提供的 Netlist。
    2. 不將 AI 推論當成模擬結果。
    3. 不把 return code = 0 當成電路設計 PASS。
    """

    if not isinstance(netlist, str) or not netlist.strip():
        return {
            "status": "NOT_CONFIGURED",
            "verified": False,
            "message": "SPICE Netlist is empty."
        }

    installation = detect_ngspice()

    if not installation["available"]:
        return {
            "status": "TOOL_NOT_FOUND",
            "verified": False,
            "message": installation["message"]
        }

    EDA_DIR.mkdir(parents=True, exist_ok=True)

    safe_task_id = "".join(
        c if c.isalnum() or c in "-_" else "_"
        for c in str(task_id)
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")

    work_dir = EDA_DIR / f"{safe_task_id}_{timestamp}"
    work_dir.mkdir(parents=True, exist_ok=True)

    netlist_path = work_dir / "design.cir"
    log_path = work_dir / "ngspice.log"
    result_path = work_dir / "result.json"

    netlist_path.write_text(
        netlist,
        encoding="utf-8"
    )

    analysis_types = detect_analysis_types(netlist)

    command = [
        installation["executable"],
        "-b",
        "-o",
        str(log_path),
        str(netlist_path)
    ]

    try:

        process = subprocess.run(
            command,
            cwd=work_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )

        log_text = ""

        if log_path.exists():
            log_text = log_path.read_text(
                encoding="utf-8",
                errors="replace"
            )

        output_text = (
            process.stdout or ""
        ) + "\n" + (
            process.stderr or ""
        ) + "\n" + log_text

        error_keywords = [
            "fatal error",
            "simulation interrupted",
            "no such vector",
            "unknown device",
            "unknown parameter"
        ]

        detected_errors = [
            keyword
            for keyword in error_keywords
            if keyword in output_text.lower()
        ]

        executed = (
            process.returncode == 0
            and not detected_errors
        )

        result = {
            "status": (
                "EXECUTED"
                if executed
                else "EXECUTION_ERROR"
            ),

            "verified": False,

            "task_id": task_id,

            "timestamp_utc": timestamp,

            "tool": "ngspice",

            "tool_path": installation["executable"],

            "return_code": process.returncode,

            "analysis_types": analysis_types,

            "netlist": str(netlist_path.relative_to(ROOT)),

            "log": str(log_path.relative_to(ROOT)),

            "detected_errors": detected_errors,

            "stdout": process.stdout[-5000:] if process.stdout else "",

            "stderr": process.stderr[-5000:] if process.stderr else "",

            "message": (
                "Simulation process completed. "
                "Engineering acceptance has not been verified."
                if executed
                else "Simulation process reported an error."
            )
        }

    except subprocess.TimeoutExpired:

        result = {
            "status": "TIMEOUT",
            "verified": False,
            "task_id": task_id,
            "tool": "ngspice",
            "analysis_types": analysis_types,
            "netlist": str(netlist_path.relative_to(ROOT)),
            "log": str(log_path.relative_to(ROOT)),
            "message": f"Simulation exceeded {timeout} seconds."
        }

    except Exception as error:

        result = {
            "status": "EXECUTION_ERROR",
            "verified": False,
            "task_id": task_id,
            "tool": "ngspice",
            "analysis_types": analysis_types,
            "message": (
                f"{type(error).__name__}: {error}"
            )
        }

    result_path.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    result["result_file"] = str(
        result_path.relative_to(ROOT)
    )

    return result
