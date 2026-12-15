import csv
import json
import math
import re

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]

# ============================================================
# 1. CONFIGURATION
# ============================================================

EXPECTED_FILES = {
    "ac": "ac.csv",
    "loopgain": "loopgain.csv",
    "transient": "tran.csv",
    "dc": "dc.csv"
}

EPSILON = 1e-15


# ============================================================
# 2. FILE AND DATA READING
# ============================================================

def normalize_name(name):
    """Normalize ngspice vector names."""

    return re.sub(
        r"[^a-z0-9]",
        "",
        str(name).lower()
    )


def read_wrdata(file_path):
    """
    Read ngspice wrdata output.

    Supports:
    - Whitespace-separated files
    - Comma-separated files
    - Header and no-header data
    - Scientific notation
    - Optional quoted headers

    Returns:
        {
            "headers": [...],
            "rows": [[...], ...]
        }
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Simulation output not found: {path}"
        )

    lines = [
        line.strip()
        for line in path.read_text(
            encoding="utf-8",
            errors="replace"
        ).splitlines()
        if line.strip()
        and not line.lstrip().startswith(("*", "#", ";"))
    ]

    if not lines:
        raise ValueError("Simulation output is empty.")

    def split_line(line):
        if "," in line:
            return [
                x.strip().strip('"')
                for x in next(csv.reader([line]))
            ]

        return re.split(r"\s+", line.strip())

    first = split_line(lines[0])

    def is_number(value):
        try:
            float(value)
            return True
        except (ValueError, TypeError):
            return False

    has_header = not all(is_number(x) for x in first)

    headers = first if has_header else []

    data_lines = lines[1:] if has_header else lines

    rows = []

    for line in data_lines:

        parts = split_line(line)

        try:
            values = [float(x) for x in parts]
        except ValueError:
            continue

        if not all(math.isfinite(x) for x in values):
            continue

        rows.append(values)

    if not rows:
        raise ValueError("No valid numerical rows found.")

    column_count = len(rows[0])

    if any(len(row) != column_count for row in rows):
        raise ValueError("Inconsistent column count.")

    if headers and len(headers) != column_count:
        raise ValueError(
            "Header and data column count mismatch."
        )

    if not headers:
        headers = [
            f"column_{i}"
            for i in range(column_count)
        ]

    return {
        "headers": headers,
        "rows": rows
    }


def find_column(headers, candidates):
    """Find a column by normalized header name."""

    normalized = [
        normalize_name(x)
        for x in headers
    ]

    for candidate in candidates:

        target = normalize_name(candidate)

        for index, name in enumerate(normalized):

            if name == target:
                return index

    return None


def get_column(data, index):
    if index is None:
        return None

    return [
        row[index]
        for row in data["rows"]
    ]


def get_xy(data, x_candidates, y_candidates):
    x_index = find_column(
        data["headers"],
        x_candidates
    )

    y_index = find_column(
        data["headers"],
        y_candidates
    )

    # Standard ngspice wrdata output:
    # scale column followed by vector columns.
    if x_index is None and len(data["headers"]) >= 2:
        x_index = 0

    if y_index is None and len(data["headers"]) >= 2:
        y_index = 1

    if x_index is None or y_index is None:
        raise ValueError(
            "Unable to identify X/Y columns."
        )

    x = get_column(data, x_index)
    y = get_column(data, y_index)

    pairs = sorted(
        (a, b)
        for a, b in zip(x, y)
        if a > 0 and math.isfinite(a) and math.isfinite(b)
    )

    if len(pairs) < 2:
        raise ValueError("Insufficient valid X/Y data.")

    return (
        [p[0] for p in pairs],
        [p[1] for p in pairs]
    )


# ============================================================
# 3. NUMERICAL HELPERS
# ============================================================

def interpolate(x1, y1, x2, y2, target):
    if abs(y2 - y1) < EPSILON:
        return x1

    ratio = (target - y1) / (y2 - y1)

    return x1 + ratio * (x2 - x1)


def interpolate_log_frequency(
    f1,
    y1,
    f2,
    y2,
    target
):
    """
    Interpolate on logarithmic frequency axis.
    """

    if f1 <= 0 or f2 <= 0:
        raise ValueError("Frequency must be positive.")

    log_f1 = math.log10(f1)
    log_f2 = math.log10(f2)

    log_result = interpolate(
        log_f1,
        y1,
        log_f2,
        y2,
        target
    )

    return 10 ** log_result

def find_crossings(x, y, target):
    """
    Find all crossing points.

    Returns:
        List of interpolated X values.
    """

    results = []

    for i in range(len(x) - 1):

        y1 = y[i]
        y2 = y[i + 1]

        if (y1 - target) * (y2 - target) > 0:
            continue

        if y1 == y2:
            continue

        if x[i] > 0 and x[i + 1] > 0:

            result = interpolate_log_frequency(
                x[i],
                y1,
                x[i + 1],
                y2,
                target
            )

        else:

            result = interpolate(
                x[i],
                y1,
                x[i + 1],
                y2,
                target
            )

        results.append(result)

    return results

def unwrap_phase(degrees):
    """
    Correct phase unwrapping.

    使用相鄰原始相位的差值，
    將相位連續展開，避免 360 度跳變。
    """

    if not degrees:
        return []

    result = [float(degrees[0])]

    for i in range(1, len(degrees)):

        current = float(degrees[i])
        previous_raw = float(degrees[i - 1])

        delta = current - previous_raw

        while delta > 180:
            delta -= 360

        while delta < -180:
            delta += 360

        result.append(result[-1] + delta)

    return result


   


# ============================================================
# 4. AC ANALYSIS
# ============================================================

def analyze_ac(file_path):
    """
    Analyze ordinary AC response.

    Expected wrdata example:
        wrdata ac.csv vdb(out) vp(out)

    Calculates:
        - Low frequency gain
        - Maximum gain
        - Minimum gain
        - Approximate -3 dB bandwidth

    Does NOT calculate phase margin.
    """

    data = read_wrdata(file_path)

    frequency, gain_db = get_xy(
        data,
        ["frequency", "freq"],
        ["vdb(out)", "db(out)", "gain_db"]
    )

    low_frequency_gain = gain_db[0]
    maximum_gain = max(gain_db)
    minimum_gain = min(gain_db)

    target = low_frequency_gain - 3.0

    crossings = find_crossings(
        frequency,
        gain_db,
        target
    )

    bandwidth = crossings[0] if crossings else None

    return {
        "frequency_start_hz": frequency[0],
        "frequency_stop_hz": frequency[-1],
        "gain_low_frequency_db": low_frequency_gain,
        "gain_max_db": maximum_gain,
        "gain_min_db": minimum_gain,
        "bandwidth_3db_hz": bandwidth,
        "data_points": len(frequency),
        "phase_margin_deg": None,
        "ugb_hz": None,
        "note": (
            "Ordinary AC transfer response is not sufficient "
            "to calculate feedback loop phase margin."
        )
    }


# ============================================================
# 5. LOOP GAIN ANALYSIS
# ============================================================


def analyze_loop_gain(file_path):
    """
    Analyze complex loop gain.

    Expected data:
        frequency, real(loopgain), imag(loopgain)

    Returns:
        UGB
        Phase Margin
        All unity gain crossings
        Multiple crossing warning
    """

    data = read_wrdata(file_path)
    headers = data["headers"]

    frequency_index = find_column(
        headers,
        ["frequency", "freq"]
    )

    real_index = find_column(
        headers,
        [
            "real(v(loopgain))",
            "real(loopgain)",
            "real"
        ]
    )

    imag_index = find_column(
        headers,
        [
            "imag(v(loopgain))",
            "imag(loopgain)",
            "imag"
        ]
    )

    # Standard three-column wrdata fallback.
    if (
        frequency_index is None
        and len(headers) >= 3
    ):
        frequency_index = 0

    if (
        real_index is None
        and len(headers) >= 3
    ):
        real_index = 1

    if (
        imag_index is None
        and len(headers) >= 3
    ):
        imag_index = 2

    if None in (
        frequency_index,
        real_index,
        imag_index
    ):
        raise ValueError(
            "Loop gain requires frequency, real and imaginary columns."
        )

    points = []

    for row in data["rows"]:

        frequency = row[frequency_index]
        real = row[real_index]
        imag = row[imag_index]

        if frequency <= 0:
            continue

        magnitude = math.hypot(real, imag)

        if magnitude <= EPSILON:
            continue

        gain_db = 20.0 * math.log10(magnitude)

        phase_deg = math.degrees(
            math.atan2(imag, real)
        )

        points.append({
            "frequency": frequency,
            "gain_db": gain_db,
            "phase_deg": phase_deg
        })

    points.sort(
        key=lambda p: p["frequency"]
    )

    if len(points) < 2:
        raise ValueError(
            "Insufficient loop gain data."
        )

    frequency = [
        p["frequency"]
        for p in points
    ]

    gain_db = [
        p["gain_db"]
        for p in points
    ]

    raw_phase = [
        p["phase_deg"]
        for p in points
    ]

    phase = unwrap_phase(raw_phase)

    # Find unity gain crossings.
    crossings = find_crossings(
        frequency,
        gain_db,
        0.0
    )

    if not crossings:
        return {
            "ugb_hz": None,
            "phase_margin_deg": None,
            "gain_db_max": max(gain_db),
            "gain_db_min": min(gain_db),
            "unity_crossings": [],
            "multiple_crossings": False,
            "data_points": len(points),
            "status": "NOT_VERIFIED",
            "message": "No 0 dB unity gain crossing found."
        }

    crossing_results = []

    for crossing in crossings:

        log_crossing = math.log10(crossing)

        crossing_phase = None

        for i in range(len(frequency) - 1):

            f1 = frequency[i]
            f2 = frequency[i + 1]

            if f1 <= crossing <= f2:

                crossing_phase = interpolate(
                    math.log10(f1),
                    phase[i],
                    math.log10(f2),
                    phase[i + 1],
                    log_crossing
                )

                break

        if crossing_phase is None:
            continue

        phase_margin = 180.0 + crossing_phase

        crossing_results.append({
            "frequency_hz": crossing,
            "phase_deg": crossing_phase,
            "phase_margin_deg": phase_margin
        })

    if not crossing_results:
        return {
            "ugb_hz": None,
            "phase_margin_deg": None,
            "unity_crossings": [],
            "multiple_crossings": False,
            "status": "NOT_VERIFIED",
            "message": "Unable to interpolate phase at unity crossing."
        }

    # Primary crossing: first crossing in frequency order.
    primary = crossing_results[0]

    return {
        "ugb_hz": primary["frequency_hz"],
        "phase_margin_deg": primary["phase_margin_deg"],
        "phase_at_ugb_deg": primary["phase_deg"],

        "gain_db_max": max(gain_db),
        "gain_db_min": min(gain_db),

        "unity_crossings": crossing_results,

        "multiple_crossings": (
            len(crossing_results) > 1
        ),

        "data_points": len(points),

        "status": "CALCULATED",

        "note": (
            "PM calculated using 180 + phase at unity crossing. "
            "Confirm return-ratio polarity and loop-break method. "
            "Multiple crossings require engineering stability review."
        )
    }

# ============================================================
# 6. TRANSIENT ANALYSIS
# ============================================================

def analyze_transient(file_path):
    """
    Analyze a single-step transient response.

    Expected:
        wrdata tran.csv v(out)

    The first column is time and the second is voltage.
    """

    data = read_wrdata(file_path)

    headers = data["headers"]

    time_index = find_column(
        headers,
        ["time", "time_s"]
    )

    voltage_index = find_column(
        headers,
        ["v(out)", "out", "voltage"]
    )

    if time_index is None:
        time_index = 0

    if voltage_index is None and len(headers) >= 2:
        voltage_index = 1

    if voltage_index is None:
        raise ValueError(
            "Transient voltage column not found."
        )

    time = get_column(data, time_index)
    voltage = get_column(data, voltage_index)

    if len(time) < 3:
        raise ValueError("Insufficient transient data.")

    if any(
        time[i + 1] <= time[i]
        for i in range(len(time) - 1)
    ):
        raise ValueError(
            "Transient time must be strictly increasing."
        )

    initial_voltage = voltage[0]
    final_voltage = sum(voltage[-max(1, len(voltage) // 20):]) / max(
        1, len(voltage) // 20
    )

    amplitude = final_voltage - initial_voltage

    if abs(amplitude) < EPSILON:
        raise ValueError(
            "Transient response amplitude is too small."
        )

    direction = 1 if amplitude > 0 else -1

    normalized = [
        direction * (v - initial_voltage)
        for v in voltage
    ]

    target_10 = abs(amplitude) * 0.1
    target_90 = abs(amplitude) * 0.9

    t10 = None
    t90 = None

    for i in range(len(time) - 1):

        if t10 is None and (
            normalized[i] <= target_10
            <= normalized[i + 1]
        ):
            t10 = interpolate(
                time[i],
                normalized[i],
                time[i + 1],
                normalized[i + 1],
                target_10
            )

        if t90 is None and (
            normalized[i] <= target_90
            <= normalized[i + 1]
        ):
            t90 = interpolate(
                time[i],
                normalized[i],
                time[i + 1],
                normalized[i + 1],
                target_90
            )

    rise_time = (
        t90 - t10
        if t10 is not None and t90 is not None
        else None
    )

    peak_voltage = (
        max(voltage)
        if direction > 0
        else min(voltage)
    )

    overshoot = max(
        0.0,
        direction * (peak_voltage - final_voltage)
    )

    overshoot_pct = (
        overshoot / abs(amplitude) * 100
    )

    tolerance = abs(amplitude) * 0.02

    settling_time = None

    for i in range(len(time)):

        remains_inside = all(
            abs(v - final_voltage) <= tolerance
            for v in voltage[i:]
        )

        if remains_inside:
            settling_time = time[i] - time[0]
            break

    return {
        "initial_voltage_v": initial_voltage,
        "final_voltage_v": final_voltage,
        "peak_voltage_v": peak_voltage,
        "rise_time_10_90_s": rise_time,
        "overshoot_pct": overshoot_pct,
        "settling_time_2pct_s": settling_time,
        "data_points": len(time),
        "note": (
            "Single-step transient approximation. "
            "Noise, multiple steps and nonlinear settling "
            "require additional analysis."
        )
    }


# ============================================================
# 7. DC ANALYSIS
# ============================================================

def analyze_dc(file_path):
    """
    Analyze DC sweep.

    Expected:
        wrdata dc.csv v(out)

    The first column is the sweep scale.
    """

    data = read_wrdata(file_path)

    headers = data["headers"]

    sweep_index = find_column(
        headers,
        ["v-sweep", "sweep", "vin", "voltage"]
    )

    output_index = find_column(
        headers,
        ["v(out)", "out", "output"]
    )

    if sweep_index is None:
        sweep_index = 0

    if output_index is None and len(headers) >= 2:
        output_index = 1

    if output_index is None:
        raise ValueError(
            "DC output column not found."
        )

    sweep = get_column(data, sweep_index)
    output = get_column(data, output_index)

    return {
        "sweep_start": sweep[0],
        "sweep_stop": sweep[-1],
        "output_min_v": min(output),
        "output_max_v": max(output),
        "output_first_v": output[0],
        "output_last_v": output[-1],
        "data_points": len(output)
    }


# ============================================================
# 8. SPECIFICATION CHECKING
# ============================================================

def check_limit(
    metric,
    actual,
    minimum=None,
    maximum=None
):
    """
    Check a metric against its specified limits.

    Missing measurements produce NOT VERIFIED.
    """

    if actual is None:

        return {
            "metric": metric,
            "actual": None,
            "minimum": minimum,
            "maximum": maximum,
            "status": "NOT VERIFIED"
        }

    if not math.isfinite(float(actual)):

        return {
            "metric": metric,
            "actual": actual,
            "minimum": minimum,
            "maximum": maximum,
            "status": "NOT VERIFIED"
        }

    passed = True

    if minimum is not None:
        passed = passed and actual >= minimum

    if maximum is not None:
        passed = passed and actual <= maximum

    return {
        "metric": metric,
        "actual": actual,
        "minimum": minimum,
        "maximum": maximum,
        "status": "PASS" if passed else "FAIL"
    }


def verify_specifications(metrics, specifications):
    """
    Compare measured metrics against simulation_specs.

    Supported:
        AC:
            gain_db_min/max
            bandwidth_hz_min/max
            phase_margin_deg_min/max
            ugb_hz_min/max

        Transient:
            rise_time_s_max
            overshoot_pct_max
            settling_time_s_max

        DC:
            output_min_v
            output_max_v
    """

    checks = []

    ac_spec = specifications.get("ac", {})
    ac_metrics = metrics.get("ac", {})
    loop_metrics = metrics.get("loopgain", {})

    # AC gain
    if "gain_db_min" in ac_spec or "gain_db_max" in ac_spec:

        checks.append(
            check_limit(
                "gain_db",
                ac_metrics.get("gain_low_frequency_db"),
                ac_spec.get("gain_db_min"),
                ac_spec.get("gain_db_max")
            )
        )

    # AC bandwidth
    if (
        "bandwidth_hz_min" in ac_spec
        or "bandwidth_hz_max" in ac_spec
    ):

        checks.append(
            check_limit(
                "bandwidth_hz",
                ac_metrics.get("bandwidth_3db_hz"),
                ac_spec.get("bandwidth_hz_min"),
                ac_spec.get("bandwidth_hz_max")
            )
        )

    # Phase margin
    if (
        "phase_margin_deg_min" in ac_spec
        or "phase_margin_deg_max" in ac_spec
    ):

        checks.append(
            check_limit(
                "phase_margin_deg",
                loop_metrics.get("phase_margin_deg"),
                ac_spec.get("phase_margin_deg_min"),
                ac_spec.get("phase_margin_deg_max")
            )
        )

    # Unity gain frequency
    if (
        "ugb_hz_min" in ac_spec
        or "ugb_hz_max" in ac_spec
    ):

        checks.append(
            check_limit(
                "ugb_hz",
                loop_metrics.get("ugb_hz"),
                ac_spec.get("ugb_hz_min"),
                ac_spec.get("ugb_hz_max")
            )
        )

    # Transient specifications
    tran_spec = specifications.get("transient", {})
    tran_metrics = metrics.get("transient", {})

    transient_mapping = {
        "rise_time_s_max": "rise_time_10_90_s",
        "overshoot_pct_max": "overshoot_pct",
        "settling_time_s_max": "settling_time_2pct_s"
    }

    for spec_key, metric_key in transient_mapping.items():

        if spec_key in tran_spec:

            checks.append(
                check_limit(
                    metric_key,
                    tran_metrics.get(metric_key),
                    maximum=tran_spec[spec_key]
                )
            )

    # DC specifications
    dc_spec = specifications.get("dc", {})
    dc_metrics = metrics.get("dc", {})

    if "output_min_v" in dc_spec:

        checks.append(
            check_limit(
                "output_min_v",
                dc_metrics.get("output_min_v"),
                minimum=dc_spec["output_min_v"]
            )
        )

    if "output_max_v" in dc_spec:

        checks.append(
            check_limit(
                "output_max_v",
                dc_metrics.get("output_max_v"),
                maximum=dc_spec["output_max_v"]
            )
        )

    if not checks:

        return {
            "status": "NOT VERIFIED",
            "checks": [],
            "message": "No supported specifications provided."
        }

    statuses = [
        item["status"]
        for item in checks
    ]

    if "FAIL" in statuses:
        overall = "FAIL"

    elif all(s == "PASS" for s in statuses):
        overall = "PASS"

    else:
        overall = "NOT VERIFIED"

    return {
        "status": overall,
        "checks": checks,
        "passed": statuses.count("PASS"),
        "failed": statuses.count("FAIL"),
        "not_verified": statuses.count("NOT VERIFIED")
    }


# ============================================================
# 9. NGSPICE RESULT PARSER
# ============================================================


def parse_ngspice_result(
    simulation_result,
    specifications=None
):
    """
    Main entry point called by engine.py.

    Reads:
        ac.csv
        loopgain.csv
        tran.csv
        dc.csv

    Writes:
        verification.json

    Returns:
        {
            "status": "PASS / FAIL / NOT VERIFIED",
            "metrics": {...},
            "verification": {...}
        }
    """

    specifications = specifications or {}

    result = {
        "status": "NOT VERIFIED",
        "overall_status": "NOT VERIFIED",
        "simulation_status": "UNKNOWN",
        "metrics": {},
        "verification": {},
        "errors": [],
        "files_found": [],
        "created_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    # --------------------------------------------------------
    # 1. Validate simulation result
    # --------------------------------------------------------

    if not isinstance(simulation_result, dict):

        result["errors"].append(
            "Invalid simulation_result object."
        )

        return result

    simulation_status = str(
        simulation_result.get("status", "UNKNOWN")
    ).upper()

    result["simulation_status"] = simulation_status

    if simulation_status != "EXECUTED":

        result["errors"].append(
            "ngspice execution was not successful."
        )

        return result

    # --------------------------------------------------------
    # 2. Resolve simulation directory
    # --------------------------------------------------------

    run_dir_value = simulation_result.get("run_dir")

    if not run_dir_value:

        result["errors"].append(
            "run_dir missing from simulation result."
        )

        return result

    run_dir = Path(run_dir_value)

    if not run_dir.is_absolute():

        root_candidate = ROOT / run_dir
        cwd_candidate = Path.cwd() / run_dir

        if root_candidate.exists():

            run_dir = root_candidate

        elif cwd_candidate.exists():

            run_dir = cwd_candidate

    if not run_dir.exists():

        result["errors"].append(
            f"Simulation directory not found: {run_dir}"
        )

        return result

    # --------------------------------------------------------
    # 3. Analyze simulation outputs
    # --------------------------------------------------------

    metrics = {}

    # AC analysis
    ac_path = run_dir / EXPECTED_FILES["ac"]

    if ac_path.exists():

        result["files_found"].append("ac.csv")

        try:

            metrics["ac"] = analyze_ac(ac_path)

        except Exception as exc:

            result["errors"].append(
                f"AC analysis error: {exc}"
            )

    # Loop gain analysis
    loop_path = run_dir / EXPECTED_FILES["loopgain"]

    if loop_path.exists():

        result["files_found"].append("loopgain.csv")

        try:

            metrics["loopgain"] = analyze_loop_gain(
                loop_path
            )

        except Exception as exc:

            result["errors"].append(
                f"Loop gain analysis error: {exc}"
            )

    # Transient analysis
    tran_path = run_dir / EXPECTED_FILES["transient"]

    if tran_path.exists():

        result["files_found"].append("tran.csv")

        try:

            metrics["transient"] = analyze_transient(
                tran_path
            )

        except Exception as exc:

            result["errors"].append(
                f"Transient analysis error: {exc}"
            )

    # DC analysis
    dc_path = run_dir / EXPECTED_FILES["dc"]

    if dc_path.exists():

        result["files_found"].append("dc.csv")

        try:

            metrics["dc"] = analyze_dc(dc_path)

        except Exception as exc:

            result["errors"].append(
                f"DC analysis error: {exc}"
            )

    result["metrics"] = metrics

    # --------------------------------------------------------
    # 4. Specification verification
    # --------------------------------------------------------

    verification = verify_specifications(
        metrics,
        specifications
    )

    result["verification"] = verification

    # Parser errors must never produce PASS.
    if result["errors"]:

        overall = "NOT VERIFIED"

    else:

        overall = verification["status"]

    result["status"] = overall
    result["overall_status"] = overall

    # --------------------------------------------------------
    # 5. Save verification report
    # --------------------------------------------------------

    report_path = run_dir / "verification.json"

    result["report_file"] = str(report_path)

    try:

        report_path.write_text(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
                default=str
            ),
            encoding="utf-8"
        )

    except Exception as exc:

        result["errors"].append(
            f"Unable to write verification report: {exc}"
        )

        result["status"] = "NOT VERIFIED"
        result["overall_status"] = "NOT VERIFIED"

    return result

    # --------------------------------------------------------
    # AC
    # --------------------------------------------------------

    ac_path = run_dir / EXPECTED_FILES["ac"]

    if ac_path.exists():

        result["files_found"].append("ac.csv")

        try:
            metrics["ac"] = analyze_ac(ac_path)

        except Exception as exc:
            result["errors"].append(
                f"AC analysis error: {exc}"
            )

    # --------------------------------------------------------
    # Loop gain
    # --------------------------------------------------------

    loop_path = run_dir / EXPECTED_FILES["loopgain"]

    if loop_path.exists():

        result["files_found"].append("loopgain.csv")

        try:
            metrics["loopgain"] = analyze_loop_gain(
                loop_path
            )

        except Exception as exc:
            result["errors"].append(
                f"Loop gain analysis error: {exc}"
            )

    # --------------------------------------------------------
    # Transient
    # --------------------------------------------------------

    tran_path = run_dir / EXPECTED_FILES["transient"]

    if tran_path.exists():

        result["files_found"].append("tran.csv")

        try:
            metrics["transient"] = analyze_transient(
                tran_path
            )

        except Exception as exc:
            result["errors"].append(
                f"Transient analysis error: {exc}"
            )

    # --------------------------------------------------------
    # DC
    # --------------------------------------------------------

    dc_path = run_dir / EXPECTED_FILES["dc"]

    if dc_path.exists():

        result["files_found"].append("dc.csv")

        try:
            metrics["dc"] = analyze_dc(dc_path)

        except Exception as exc:
            result["errors"].append(
                f"DC analysis error: {exc}"
            )

    result["metrics"] = metrics

    # --------------------------------------------------------
    # Specification verification
    # --------------------------------------------------------

    verification = verify_specifications(
        metrics,
        specifications
    )

    result["verification"] = verification

    # Parser errors must never produce PASS.
    if result["errors"]:

        overall = "NOT VERIFIED"

    else:

        overall = verification["status"]

    result["status"] = overall
    result["overall_status"] = overall

    # --------------------------------------------------------
    # Save JSON report
    # --------------------------------------------------------

    report_path = run_dir / "verification.json"

    try:

        report_path.write_text(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
                default=str
            ),
            encoding="utf-8"
        )

        result["report_file"] = str(report_path)

    except Exception as exc:

        result["errors"].append(
            f"Unable to write verification report: {exc}"
        )

        result["status"] = "NOT VERIFIED"
        result["overall_status"] = "NOT VERIFIED"

    return result
