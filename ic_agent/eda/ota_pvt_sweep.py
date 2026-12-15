# ic_agent/eda/ota_pvt_sweep.py

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
import shutil
import subprocess

from datetime import datetime, timezone
from pathlib import Path
from string import Template


from .spice_parser import analyze_loop_gain


def safe_name(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value))


def load_config(config_path):
    path = Path(config_path).resolve()

    with path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    config["_config_dir"] = str(path.parent)
    return config


def resolve_path(config, value):
    path = Path(value)

    if not path.is_absolute():
        path = Path(config["_config_dir"]) / path

    return path.resolve()


def validate_config(config):
    required = [
        "corners",
        "vdd_conditions",
        "cload_conditions",
        "netlist_template",
        "specifications",
    ]

    for key in required:
        if key not in config:
            raise ValueError(f"Missing config field: {key}")

    if len(config["corners"]) != 3:
        raise ValueError("A01 requires exactly 3 process corners.")

    if len(config["vdd_conditions"]) != 3:
        raise ValueError("A01 requires exactly 3 VDD conditions.")

    if len(config["cload_conditions"]) != 2:
        raise ValueError("A01 requires exactly 2 Cload conditions.")

    corner_names = {
        item["name"].upper()
        for item in config["corners"]
    }

    if corner_names != {"TT", "SS", "FF"}:
        raise ValueError("Process corners must be TT, SS and FF.")

    for item in config["vdd_conditions"]:
        voltage = float(item["voltage_v"])

        if not math.isfinite(voltage) or voltage <= 0:
            raise ValueError(
                f"Invalid VDD value: {item}"
            )

    for item in config["cload_conditions"]:
        capacitance = float(item["capacitance_f"])

        if not math.isfinite(capacitance) or capacitance <= 0:
            raise ValueError(
                f"Invalid Cload value: {item}"
            )

    specs = config["specifications"]

    if "phase_margin_deg_min" not in specs:
        raise ValueError("Missing phase_margin_deg_min")

    if "ugb_hz_min" not in specs:
        raise ValueError("Missing ugb_hz_min")


def build_matrix(config):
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


def build_model_directive(config, corner):
    model_path = resolve_path(
        config,
        corner["model_file"],
    )

    if not model_path.exists():
        raise FileNotFoundError(
            f"PDK model file not found: {model_path}"
        )

    section = str(
        corner.get("model_section", "")
    ).strip()

    escaped_path = str(model_path).replace("\\", "/")

    if section:
        return f'.lib "{escaped_path}" {section}'

    return f'.include "{escaped_path}"'


def render_netlist(
    template_path,
    output_path,
    run_id,
    model_directive,
    vdd,
    cload,
):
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


def extract_metric(data, aliases):
    """
    Accept common metric-key variations from spice_parser.
    """

    if not isinstance(data, dict):
        return None

    normalized = {
        re.sub(r"[^a-z0-9]", "", str(key).lower()): value
        for key, value in data.items()
    }

    for alias in aliases:
        key = re.sub(
            r"[^a-z0-9]",
            "",
            alias.lower(),
        )

        if key in normalized:
            try:
                value = float(normalized[key])

                if math.isfinite(value):
                    return value
            except (TypeError, ValueError):
                pass

    return None


def parse_loopgain(csv_path):
    result = analyze_loop_gain(str(csv_path))

    if not isinstance(result, dict):
        raise ValueError(
            "analyze_loop_gain did not return a dictionary."
        )

    # Support parser output with nested metrics.
    data = result.get("metrics", result)

    if isinstance(data, dict) and "loopgain" in data:
        data = data["loopgain"]

    pm = extract_metric(
        data,
        [
            "phase_margin_deg",
            "phase_margin",
            "pm_deg",
            "pm",
        ],
    )

    ugb = extract_metric(
        data,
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

    return {
        "phase_margin_deg": pm,
        "ugb_hz": ugb,
        "raw_parser_result": result,
    }


def verify_metrics(metrics, specifications):
    pm_min = float(
        specifications["phase_margin_deg_min"]
    )

    ugb_min = float(
        specifications["ugb_hz_min"]
    )

    pm = metrics.get("phase_margin_deg")
    ugb = metrics.get("ugb_hz")

    checks = {
        "PM": {
            "measured": pm,
            "limit": pm_min,
            "unit": "deg",
            "status": (
                "PASS"
                if pm is not None and pm >= pm_min
                else "FAIL"
            ),
        },
        "UGB": {
            "measured": ugb,
            "limit": ugb_min,
            "unit": "Hz",
            "status": (
                "PASS"
                if ugb is not None and ugb >= ugb_min
                else "FAIL"
            ),
        },
    }

    passed = all(
        item["status"] == "PASS"
        for item in checks.values()
    )

    return checks, ("PASS" if passed else "FAIL")


def run_one(config, item, index, total, output_root):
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
    run_dir.mkdir(parents=True, exist_ok=True)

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
        "error": None,
    }

    try:
        model_directive = build_model_directive(
            config,
            corner,
        )

        template_path = resolve_path(
            config,
            config["netlist_template"],
        )

        if not template_path.exists():
            raise FileNotFoundError(
                f"Netlist template not found: {template_path}"
            )

        netlist_path = run_dir / "ota_loopgain.cir"

        render_netlist(
            template_path=template_path,
            output_path=netlist_path,
            run_id=run_id,
            model_directive=model_directive,
            vdd=vdd["voltage_v"],
            cload=cload["capacitance_f"],
        )

        executable = config.get(
            "ngspice_executable",
            "ngspice",
        )

        if shutil.which(executable) is None:
            raise RuntimeError(
                f"ngspice executable not found: {executable}"
            )

        timeout = int(
            config.get("timeout_seconds", 120)
        )

        completed = subprocess.run(
            [executable, "-b", netlist_path.name],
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

        csv_path = run_dir / "loopgain.csv"

        if not csv_path.exists():
            raise FileNotFoundError(
                "loopgain.csv was not generated."
            )

        record["simulation_status"] = "EXECUTED"

        metrics = parse_loopgain(csv_path)

        record["phase_margin_deg"] = (
            metrics["phase_margin_deg"]
        )

        record["ugb_hz"] = metrics["ugb_hz"]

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
        record["error"] = "ngspice timeout"

    except Exception as exc:
        record["simulation_status"] = "ERROR"
        record["error"] = str(exc)

    (run_dir / "result.json").write_text(
        json.dumps(
            record,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(
        f"[{index}/{total}] {run_id}: "
        f"{record['simulation_status']} / "
        f"{record['verification_status']}"
    )

    return record


def write_csv(results, output_path):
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


def write_markdown(results, output_path, overall):
    lines = [
        "# OTA PVT Corner Sweep Report",
        "",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        f"- Total runs: {len(results)}",
        f"- Overall status: **{overall}**",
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
        "## Acceptance Criteria",
        "",
        "- PM >= 60 deg",
        "- UGB >= 20 MHz",
        "- All 18 runs must execute successfully.",
        "- All 18 runs must pass both checks.",
        "",
        "A PASS result is a simulation result only. "
        "It does not establish silicon or foundry signoff.",
    ])

    output_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


def run_ota_pvt_sweep(config_path):
    config = load_config(config_path)
    validate_config(config)

    matrix = build_matrix(config)

    if len(matrix) != 18:
        raise RuntimeError(
            f"Expected 18 runs, got {len(matrix)}"
        )

    output_root = resolve_path(
        config,
        config.get("output_dir", "reports/ota_pvt"),
    )

    output_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []

    for index, item in enumerate(matrix, start=1):
        result = run_one(
            config=config,
            item=item,
            index=index,
            total=len(matrix),
            output_root=output_root,
        )

        results.append(result)

    all_simulated = all(
        r["simulation_status"] == "EXECUTED"
        for r in results
    )

    all_passed = all(
        r["verification_status"] == "PASS"
        for r in results
    )

    overall = (
        "PASS"
        if all_simulated and all_passed
        else "FAIL"
    )

    summary = {
        "project_id": config.get("project_id", "ANA"),
        "task_id": config.get("task_id", "A01"),
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "total_runs": len(results),
        "simulation_success_count": sum(
            r["simulation_status"] == "EXECUTED"
            for r in results
        ),
        "verification_pass_count": sum(
            r["verification_status"] == "PASS"
            for r in results
        ),
        "overall_status": overall,
        "results": results,
    }

    (output_root / "summary.json").write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    write_csv(
        results,
        output_root / "pvt_matrix.csv",
    )

    write_markdown(
        results,
        output_root / "pvt_report.md",
        overall,
    )

    print("\n===== OTA PVT SWEEP SUMMARY =====")
    print(f"Total runs: {len(results)}")
    print(
        "Simulation success: "
        f"{summary['simulation_success_count']}/18"
    )
    print(
        "Verification pass: "
        f"{summary['verification_pass_count']}/18"
    )
    print(f"Overall: {overall}")
    print(f"Output: {output_root}")

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="OTA 18-point PVT Corner Sweep Engine"
    )

    parser.add_argument(
        "--config",
        default="config/ota_pvt_sweep.json",
    )

    args = parser.parse_args()

    run_ota_pvt_sweep(args.config)


if __name__ == "__main__":
    main()
