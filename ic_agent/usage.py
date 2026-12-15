import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE_DIR = Path(__file__).resolve().parent.parent
USAGE_FILE = BASE_DIR / "data" / "usage.json"

TZ = timezone(timedelta(hours=8))


def load_usage():
    if not USAGE_FILE.exists():
        return {"records": []}

    try:
        return json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"records": []}


def save_usage(data):
    USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = USAGE_FILE.with_suffix(".tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    temp.replace(USAGE_FILE)


def record_usage(
    agent,
    project,
    model,
    input_tokens,
    output_tokens,
    input_price_per_million,
    output_price_per_million
):
    input_tokens = int(input_tokens or 0)
    output_tokens = int(output_tokens or 0)

    input_cost = (
        input_tokens * input_price_per_million / 1_000_000
    )

    output_cost = (
        output_tokens * output_price_per_million / 1_000_000
    )

    record = {
        "timestamp": datetime.now(TZ).isoformat(),
        "date": datetime.now(TZ).date().isoformat(),
        "agent": agent,
        "project": project,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "input_cost": input_cost,
        "output_cost": output_cost,
        "total_cost": input_cost + output_cost
    }

    data = load_usage()
    data["records"].append(record)
    save_usage(data)

    return record
