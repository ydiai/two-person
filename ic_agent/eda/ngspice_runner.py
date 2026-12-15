
# ic_agent/eda/ngspice_runner.py

import json
import re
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

    checks = {
        "OPERATING_POINT": r"(?im)^\s*\.op\b",
        "DC_SWEEP": r"(?im)^\s*\.dc\b",
        "AC_ANALYSIS": r"(?im)^\s*\.ac\b",
        "TRANSIENT": r"(?im)^\s*\.tran\b",
        "NOISE": r"(?im)^\s*\.noise\b"
    }

    found = []

    for analysis, pattern in checks.items():
        if re.search(pattern, netlist):
            found.append(analysis)

    return found


def list_output_files(work_dir):
    """列出模擬目錄中的輸出檔案。"""

    output_files = []

    for path in sorted(work_dir.rglob("*")):
        if path.is_file() and path.name != "result.json":
            try:
                output_files.append(
                    str(path.relative_to(ROOT))
                )
            except ValueError:
                output_files.append(str(path))

    return output_files


def relative_path(path):
    """將路徑轉為相對 repository 的路徑。"""

    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


def save_result(result, result_path):
    """儲存模擬結果 JSON。"""

    result_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    result["result_file"] = relative_path(result_path)

    result_path.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    return result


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
    3. return code = 0 不代表電路設計 PASS。
    4. run_dir 提供給 spice_parser.py 使用。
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

    EDA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    safe_task_id = "".join(
        c if c.isalnum() or c in "-_" else "_"
        for c in str(task_id)
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")

    work_dir = EDA_DIR / f"{safe_task_id}_{timestamp}"
    work_dir.mkdir(
        parents=True,
        exist_ok=True
    )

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

    base_result = {
        "task_id": task_id,
        "timestamp_utc": timestamp,
        "tool": "ngspice",
        "tool_path": installation["executable"],
        "analysis_types": analysis_types,
        "run_dir": relative_path(work_dir),
        "netlist": relative_path(netlist_path),
        "log": relative_path(log_path),
        "verified": False
    }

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
            (process.stdout or "")
            + "\n"
            + (process.stderr or "")
            + "\n"
            + log_text
        )

        error_keywords = [
            "fatal error",
            "simulation interrupted",
            "no such vector",
            "unknown device",
            "unknown parameter",
            "singular matrix",
            "timestep too small"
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
            **base_result,

            "status": (
                "EXECUTED"
                if executed
                else "EXECUTION_ERROR"
            ),

            "return_code": process.returncode,

            "detected_errors": detected_errors,

            "stdout": (
                process.stdout[-5000:]
                if process.stdout else ""
            ),

            "stderr": (
                process.stderr[-5000:]
                if process.stderr else ""
            ),

            "output_files": list_output_files(work_dir),

            "message": (
                "Simulation process completed. "
                "Engineering acceptance has not been verified."
                if executed
                else "Simulation process reported an error."
            )
        }

    except subprocess.TimeoutExpired as error:
        result = {
            **base_result,
            "status": "TIMEOUT",
            "return_code": None,
            "detected_errors": [],
            "stdout": (
                error.stdout[-5000:]
                if isinstance(error.stdout, str)
                else ""
            ),
            "stderr": (
                error.stderr[-5000:]
                if isinstance(error.stderr, str)
                else ""
            ),
            "output_files": list_output_files(work_dir),
            "message": f"Simulation exceeded {timeout} seconds."
        }

    except Exception as error:
        result = {
            **base_result,
            "status": "EXECUTION_ERROR",
            "return_code": None,
            "detected_errors": [],
            "output_files": list_output_files(work_dir),
            "message": (
                f"{type(error).__name__}: {error}"
            )
        }

    return save_result(
        result,
        result_path
    )
