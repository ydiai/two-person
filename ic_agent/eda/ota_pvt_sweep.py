
# ic_agent/eda/ota_pvt_sweep.py

from __future__ import annotations

import argparse
import csv
import itertools
import json
import logging
import math
import re
import shutil
import subprocess

from datetime import datetime, timezone
from pathlib import Path
from string import Template
from typing import Any

from .spice_parser import analyze_loop_gain


# ============================================================
# LOGGER
# ============================================================

logger = logging.getLogger(__name__)

if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )


# ============================================================
# PATH SETTINGS
# ============================================================

ROOT = Path(__file__).resolve().parents[2]


def safe_name(value: Any) -> str:
    """Convert arbitrary text into a filesystem-safe name."""

    return re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        str(value),
    ).strip("_")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ============================================================
# CONFIGURATION
# ============================================================

def load_config(config_path: str | Path) -> dict:
    """
    Load JSON configuration.

    Relative paths inside the config are resolved from
    the configuration file directory.
    """

    path = Path(config_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(
            f"PVT configuration not found: {path}"
        )

    with path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    if not isinstance(config, dict):
        raise ValueError(
            "PVT configuration must be a JSON object."
        )

    config["_config_dir"] = str(path.parent)

    return config


def resolve_path(
    config: dict,
    value: str | Path,
) -> Path:
    """Resolve a path relative to the config directory."""

    path = Path(value).expanduser()

    if not path.is_absolute():
        path = Path(
            config["_config_dir"]
        ) / path

    return path.resolve()


def validate_config(config: dict) -> None:
    """Validate all mandatory PVT sweep settings."""

    required = [
        "corners",
        "vdd_conditions",
        "cload_conditions",
        "netlist_template",
        "specifications",
    ]

    for key in required:
        if key not in config:
            raise ValueError(
                f"Missing config field: {key}"
            )

    if len(config["corners"]) != 3:
        raise ValueError(
            "A01 requires exactly 3 process corners."
        )

    if len(config["vdd_conditions"]) != 3:
        raise ValueError(
            "A01 requires exactly 3 VDD conditions."
        )

    if len(config["cload_conditions"]) != 2:
        raise ValueError(
            "A01 requires exactly 2 Cload conditions."
        )

    corner_names = {
        str(item["name"]).upper()
        for item in config["corners"]
    }

    if corner_names != {"TT", "SS", "FF"}:
        raise ValueError(
            "Process corners must be TT, SS and FF."
        )

    # Validate model file fields.
    for corner in config["corners"]:
        if not corner.get("model_file"):
            raise ValueError(
                f"Missing model_file for corner: {corner}"
            )

    # Validate VDD.
    for item in config["vdd_conditions"]:
        voltage = float(item["voltage_v"])

        if not math.isfinite(voltage) or voltage <= 0:
            raise ValueError(
                f"Invalid VDD value: {item}"
            )

    # Validate Cload.
    for item in config["cload_conditions"]:
        capacitance = float(item["capacitance_f"])

        if not math.isfinite(capacitance) or capacitance <= 0:
            raise ValueError(
                f"Invalid Cload value: {item}"
            )

    # Validate specifications.
    specs = config["specifications"]

    if "phase_margin_deg_min" not in specs:
        raise ValueError(
            "Missing phase_margin_deg_min"
        )

    if "ugb_hz_min" not in specs:
        raise ValueError(
            "Missing ugb_hz_min"
        )

    pm_min = float(specs["phase_margin_deg_min"])
    ugb_min = float(specs["ugb_hz_min"])

    if not math.isfinite(pm_min) or not 0 <= pm_min <= 180:
        raise ValueError(
            "Invalid phase_margin_deg_min."
        )

    if not math.isfinite(ugb_min) or ugb_min <= 0:
        raise ValueError(
            "Invalid ugb_hz_min."
        )

    timeout = int(config.get("timeout_seconds", 120))

    if timeout <= 0:
        raise ValueError(
            "timeout_seconds must be greater than zero."
        )


# ============================================================
# PVT MATRIX
# ============================================================

def build_matrix(config: dict) -> list[dict]:
    """Build TT/SS/FF x VDD x Cload matrix."""

    combinations = itertools.product(
        config["corners"],
        config["vdd_conditions"],
        config["cload_conditions"],
    )

    matrix = []

    for corner, vdd, cload in combinations:
        matrix.append({
            "corner": corner,
            "vdd": vdd,
            "cload": cload,
        })

    return matrix


# ============================================================
# MODEL DIRECTIVE
# ============================================================

def build_model_directive(
    config: dict,
    corner: dict,
) -> str:
    """Build ngspice .include or .lib directive."""

    model_path = resolve_path(
        config,
        corner["model_file"],
    )

    if not model_path.exists():
        raise FileNotFoundError(
            f"PDK model file not found: {model_path}"
        )

    escaped_path = str(model_path).replace("\\", "/")

    section = str(
        corner.get("model_section", "")
    ).strip()

    if section:
        return (
            f'.lib "{escaped_path}" '
            f'{section}'
        )

    return f'.include "{escaped_path}"'


# ============================================================
# NETLIST RENDERING
# ============================================================

def render_netlist(
    template_path: Path,
    output_path: Path,
    run_id: str,
    model_directive: str,
    vdd: float,
    cload: float,
) -> None:
    """
    Render the SPICE template.

    Supported placeholders:

    ${RUN_ID}
    ${MODEL_DIRECTIVE}
    ${VDD}
    ${CLOAD}
    ${OUTPUT_FILE}
    """

    template_text = template_path.read_text(
        encoding="utf-8"
    )

    template = Template(template_text)

    rendered = template.substitute({
        "RUN_ID": run_id,
        "MODEL_DIRECTIVE": model_directive,
        "VDD": f"{float(vdd):.12g}",
        "CLOAD": f"{float(cload):.12g}",
        "OUTPUT_FILE": "loopgain.csv",
    })

    output_path.write_text(
        rendered,
        encoding="utf-8",
    )


# ============================================================
# METRIC EXTRACTION
# ============================================================

def normalize_key(value: str) -> str:
    return re.sub(
        r"[^a-z0-9]",
        "",
        str(value).lower(),
    )


def extract_metric(
    data: Any,
    aliases: list[str],
) -> float | None:
    """Extract numeric metric from parser output."""

    if not isinstance(data, dict):
        return None

    normalized = {
        normalize_key(key): value
        for key, value in data.items()
    }

    for alias in aliases:
        key = normalize_key(alias)

        if key not in normalized:
            continue

        try:
            value = float(normalized[key])

            if math.isfinite(value):
                return value

        except (TypeError, ValueError):
            continue

    return None


def extract_nested_metric(
    result: dict,
    aliases: list[str],
) -> float | None:
    """
    Search common parser result structures.

    Supports:
      metrics.phase_margin_deg
      loopgain.phase_margin_deg
      phase_margin_deg
      results.loopgain.phase_margin_deg
    """

    candidates = [result]

    for key in (
        "metrics",
        "loopgain",
        "results",
        "analysis",
    ):
        value = result.get(key)

        if isinstance(value, dict):
            candidates.append(value)

            nested = value.get("loopgain")

            if isinstance(nested, dict):
                candidates.append(nested)

    for candidate in candidates:
        value = extract_metric(
            candidate,
            aliases,
        )

        if value is not None:
            return value

    return None


def parse_loopgain(
    csv_path: Path,
) -> dict:
    """
    Analyze loop-gain CSV using spice_parser.py.

    Required metrics:
      - Phase Margin (degree)
      - Unity Gain Bandwidth (Hz)

    This function does not independently validate
    the physical correctness of the loop-break setup.
    """

    result = analyze_loop_gain(
        str(csv_path)
    )

    if not isinstance(result, dict):
        raise ValueError(
            "analyze_loop_gain did not return a dictionary."
        )

    pm = extract_nested_metric(
        result,
        [
            "phase_margin_deg",
            "phase_margin",
            "pm_deg",
            "pm",
        ],
    )

    ugb = extract_nested_metric(
        result,
        [
            "ugb_hz",
            "unity_gain_frequency_hz",
            "unity_gain_frequency",
            "gain_crossover_hz",
        ],
    )

    if pm is None or ugb is None:
        raise ValueError(
            "Parser did not provide both PM and UGB. "
            f"Parser output: {result}"
        )

    if pm < -180 or pm > 360:
        raise ValueError(
            f"Unreasonable phase margin: {pm}"
        )

    if ugb <= 0:
        raise ValueError(
            f"Invalid UGB value: {ugb}"
        )

    return {
        "phase_margin_deg": pm,
        "ugb_hz": ugb,
        "raw_parser_result": result,
    }


# ============================================================
# SPECIFICATION VERIFICATION
# ============================================================

def verify_metrics(
    metrics: dict,
    specifications: dict,
) -> tuple[dict, str]:
    """Check PM and UGB against engineering limits."""

    pm_min = float(
        specifications["phase_margin_deg_min"]
    )

    ugb_min = float(
        specifications["ugb_hz_min"]
    )

    pm = metrics.get("phase_margin_deg")
    ugb = metrics.get("ugb_hz")

    pm_valid = (
        isinstance(pm, (int, float))
        and math.isfinite(float(pm))
    )

    ugb_valid = (
        isinstance(ugb, (int, float))
        and math.isfinite(float(ugb))
    )

    checks = {
        "PM": {
            "measured": pm,
            "limit": pm_min,
            "unit": "deg",
            "comparison": ">=",
            "status": (
                "PASS"
                if pm_valid and float(pm) >= pm_min
                else "FAIL"
            ),
        },
        "UGB": {
            "measured": ugb,
            "limit": ugb_min,
            "unit": "Hz",
            "comparison": ">=",
            "status": (
                "PASS"
                if ugb_valid and float(ugb) >= ugb_min
                else "FAIL"
            ),
        },
    }

    passed = all(
        item["status"] == "PASS"
        for item in checks.values()
    )

    return (
        checks,
        "PASS" if passed else "FAIL",
    )


# ============================================================
# SINGLE PVT RUN
# ============================================================

def run_one(
    config: dict,
    item: dict,
    index: int,
    total: int,
    output_root: Path,
) -> dict:
    """Execute one PVT simulation and verification."""

    corner = item["corner"]
    vdd = item["vdd"]
    cload = item["cload"]

    run_id = (
        f"{index:02d}_"
        f"{safe_name(corner['name'])}_"
        f"{safe_name(vdd['name'])}_"
        f"{safe_name(cload['name'])}"
    )

    run_dir = output_root / run_id

    run_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    record = {
        "run_id": run_id,
        "corner": corner["name"],
        "vdd_condition": vdd["name"],
        "vdd_v": float(vdd["voltage_v"]),
        "cload_condition": cload["name"],
        "cload_f": float(cload["capacitance_f"]),
        "simulation_status": "NOT_RUN",
        "verification_status": "NOT_VERIFIED",
        "phase_margin_deg": None,
        "ugb_hz": None,
        "checks": {},
        "error": None,
        "run_dir": str(run_dir),
        "generated_at": utc_now(),
    }

    try:
        # ----------------------------------------------------
        # Model
        # ----------------------------------------------------

        model_directive = build_model_directive(
            config,
            corner,
        )

        # ----------------------------------------------------
        # Template
        # ----------------------------------------------------

        template_path = resolve_path(
            config,
            config["netlist_template"],
        )

        if not template_path.exists():
            raise FileNotFoundError(
                f"Netlist template not found: {template_path}"
            )

        # ----------------------------------------------------
        # Render
        # ----------------------------------------------------

        netlist_path = run_dir / "ota_loopgain.cir"

        render_netlist(
            template_path=template_path,
            output_path=netlist_path,
            run_id=run_id,
            model_directive=model_directive,
            vdd=float(vdd["voltage_v"]),
            cload=float(cload["capacitance_f"]),
        )

        # ----------------------------------------------------
        # ngspice executable
        # ----------------------------------------------------

        executable = str(
            config.get(
                "ngspice_executable",
                "ngspice",
            )
        )

        if shutil.which(executable) is None:
            raise RuntimeError(
                f"ngspice executable not found: {executable}"
            )

        timeout = int(
            config.get("timeout_seconds", 120)
        )

        # ----------------------------------------------------
        # Execute
        # ----------------------------------------------------

        completed = subprocess.run(
            [
                executable,
                "-b",
                netlist_path.name,
            ],
            cwd=run_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

        (run_dir / "ngspice.stdout.log").write_text(
            completed.stdout or "",
            encoding="utf-8",
        )

        (run_dir / "ngspice.stderr.log").write_text(
            completed.stderr or "",
            encoding="utf-8",
        )

        if completed.returncode != 0:
            raise RuntimeError(
                "ngspice failed with return code "
                f"{completed.returncode}"
            )

        # ----------------------------------------------------
        # Check output
        # ----------------------------------------------------

        csv_path = run_dir / "loopgain.csv"

        if not csv_path.exists():
            raise FileNotFoundError(
                "loopgain.csv was not generated."
            )

        if csv_path.stat().st_size == 0:
            raise ValueError(
                "loopgain.csv is empty."
            )

        record["simulation_status"] = "EXECUTED"

        # ----------------------------------------------------
        # Parse loop gain
        # ----------------------------------------------------

        metrics = parse_loopgain(
            csv_path
        )

        record["phase_margin_deg"] = (
            metrics["phase_margin_deg"]
        )

        record["ugb_hz"] = (
            metrics["ugb_hz"]
        )

        # ----------------------------------------------------
        # Verify specifications
        # ----------------------------------------------------

        checks, verification_status = verify_metrics(
            metrics,
            config["specifications"],
        )

        record["checks"] = checks

        record["verification_status"] = (
            verification_status
        )

    except subprocess.TimeoutExpired:
        record["simulation_status"] = "TIMEOUT"
        record["verification_status"] = "NOT_VERIFIED"
        record["error"] = (
            f"ngspice exceeded "
            f"{config.get('timeout_seconds', 120)} seconds."
        )

    except FileNotFoundError as exc:
        record["simulation_status"] = "ERROR"
        record["verification_status"] = "NOT_VERIFIED"
        record["error"] = str(exc)

    except Exception as exc:
        record["simulation_status"] = "ERROR"
        record["verification_status"] = "NOT_VERIFIED"
        record["error"] = str(exc)

        logger.exception(
            "PVT run failed: %s",
            run_id,
        )

    # --------------------------------------------------------
    # Write result
    # --------------------------------------------------------

    result_path = run_dir / "result.json"

    result_path.write_text(
        json.dumps(
            record,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    logger.info(
        "[%d/%d] %s: %s / %s",
        index,
        total,
        run_id,
        record["simulation_status"],
        record["verification_status"],
    )

    return record


# ============================================================
# CSV REPORT
# ============================================================

def write_csv(
    results: list[dict],
    output_path: Path,
) -> None:
    fields = [
        "run_id",
        "corner",
        "vdd_condition",
        "vdd_v",
        "cload_condition",
        "cload_f",
        "simulation_status",
        "verification_status",
        "phase_margin_deg",
        "ugb_hz",
        "error",
        "run_dir",
    ]

    with output_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fields,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(results)


# ============================================================
# MARKDOWN REPORT
# ============================================================

def write_markdown(
    results: list[dict],
    output_path: Path,
    overall: str,
    specifications: dict,
) -> None:

    pm_limit = float(
        specifications["phase_margin_deg_min"]
    )

    ugb_limit = float(
        specifications["ugb_hz_min"]
    )

    lines = [
        "# OTA PVT Corner Sweep Report",
        "",
        f"- Generated: {utc_now()}",
        f"- Total runs: {len(results)}",
        f"- Overall status: **{overall}**",
        "",
        "## Acceptance Criteria",
        "",
        f"- PM >= {pm_limit:g} deg",
        f"- UGB >= {ugb_limit / 1e6:g} MHz",
        f"- All {len(results)} runs must execute successfully.",
        f"- All {len(results)} runs must pass both checks.",
        "",
        "## PVT Matrix",
        "",
        "| Corner | VDD | Cload | PM (deg) | UGB (MHz) | Simulation | Verification |",
        "|---|---:|---:|---:|---:|---|---|",
    ]

    for r in results:

        pm = (
            f"{r['phase_margin_deg']:.2f}"
            if r["phase_margin_deg"] is not None
            else "N/A"
        )

        ugb = (
            f"{r['ugb_hz'] / 1e6:.3f}"
            if r["ugb_hz"] is not None
            else "N/A"
        )

        lines.append(
            f"| {r['corner']} "
            f"| {r['vdd_v']:.6g} V "
            f"| {r['cload_f']:.6g} F "
            f"| {pm} "
            f"| {ugb} "
            f"| {r['simulation_status']} "
            f"| {r['verification_status']} |"
        )

    lines.extend([
        "",
        "## Engineering Interpretation",
        "",
        "- EXECUTED means ngspice completed successfully.",
        "- PASS means the parsed PM and UGB met configured limits.",
        "- NOT_VERIFIED means required evidence was unavailable.",
        "- Simulation PASS is not equivalent to silicon signoff.",
        "- Confirm PDK model validity, loop-break polarity, "
        "testbench and extraction conditions.",
        "",
    ])

    output_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


# ============================================================
# MAIN PVT SWEEP
# ============================================================

def run_ota_pvt_sweep(
    config_path: str | Path,
) -> dict:
    """
    Run the complete 18-point OTA PVT sweep.

    Overall PASS requires:
      1. Exactly 18 runs.
      2. All ngspice runs executed.
      3. All PM checks passed.
      4. All UGB checks passed.
    """

    config = load_config(
        config_path
    )

    validate_config(
        config
    )

    matrix = build_matrix(
        config
    )

    if len(matrix) != 18:
        raise RuntimeError(
            f"Expected 18 runs, got {len(matrix)}"
        )

    output_root = resolve_path(
        config,
        config.get(
            "output_dir",
            "reports/ota_pvt",
        ),
    )

    output_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []

    logger.info(
        "Starting OTA PVT sweep: %d runs",
        len(matrix),
    )

    for index, item in enumerate(
        matrix,
        start=1,
    ):

        result = run_one(
            config=config,
            item=item,
            index=index,
            total=len(matrix),
            output_root=output_root,
        )

        results.append(
            result
        )

    # --------------------------------------------------------
    # Overall status
    # --------------------------------------------------------

    all_simulated = (
        len(results) == 18
        and all(
            r["simulation_status"] == "EXECUTED"
            for r in results
        )
    )

    all_passed = (
        len(results) == 18
        and all(
            r["verification_status"] == "PASS"
            for r in results
        )
    )

    overall = (
        "PASS"
        if all_simulated and all_passed
        else "FAIL"
    )

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    summary = {
        "project_id": config.get(
            "project_id",
            "ANA",
        ),
        "task_id": config.get(
            "task_id",
            "A01",
        ),
        "generated_at": utc_now(),
        "total_runs": len(results),
        "simulation_success_count": sum(
            r["simulation_status"] == "EXECUTED"
            for r in results
        ),
        "verification_pass_count": sum(
            r["verification_status"] == "PASS"
            for r in results
        ),
        "verification_not_verified_count": sum(
            r["verification_status"] == "NOT_VERIFIED"
            for r in results
        ),
        "overall_status": overall,
        "specifications": config["specifications"],
        "results": results,
    }

    # --------------------------------------------------------
    # Write summary JSON
    # --------------------------------------------------------

    summary_path = output_root / "summary.json"

    summary_path.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # --------------------------------------------------------
    # Write CSV
    # --------------------------------------------------------

    write_csv(
        results,
        output_root / "pvt_matrix.csv",
    )

    # --------------------------------------------------------
    # Write Markdown
    # --------------------------------------------------------

    write_markdown(
        results,
        output_root / "pvt_report.md",
        overall,
        config["specifications"],
    )

    # --------------------------------------------------------
    # Console summary
    # --------------------------------------------------------

    logger.info("===== OTA PVT SWEEP SUMMARY =====")

    logger.info(
        "Total runs: %d",
        summary["total_runs"],
    )

    logger.info(
        "Simulation success: %d/18",
        summary["simulation_success_count"],
    )

    logger.info(
        "Verification pass: %d/18",
        summary["verification_pass_count"],
    )

    logger.info(
        "Overall: %s",
        overall,
    )

    logger.info(
        "Output: %s",
        output_root,
    )

    return summary


# ============================================================
# COMMAND LINE
# ============================================================

def main() -> None:

    parser = argparse.ArgumentParser(
        description=(
            "OTA 18-point PVT Corner Sweep Engine"
        )
    )

    parser.add_argument(
        "--config",
        default="config/ota_pvt_sweep.json",
        help="Path to PVT JSON configuration.",
    )

    args = parser.parse_args()

    summary = run_ota_pvt_sweep(
        args.config
    )

    if summary["overall_status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
