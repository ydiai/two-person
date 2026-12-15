
import os
from datetime import datetime, timezone, timedelta

from ic_agent.usage import load_usage

TZ = timezone(timedelta(hours=8))

DAILY_BUDGET_USD = float(
    os.getenv("DAILY_BUDGET_USD", "2.0")
)


def today_cost():
    today = datetime.now(TZ).date().isoformat()
    data = load_usage()

    return sum(
        float(r.get("total_cost", 0))
        for r in data["records"]
        if r.get("date") == today
    )


def can_call_api(estimated_cost=0.0):
    current = today_cost()

    if current >= DAILY_BUDGET_USD:
        return False

    if current + estimated_cost > DAILY_BUDGET_USD:
        return False

    return True


def budget_status():
    current = today_cost()

    return {
        "daily_budget": DAILY_BUDGET_USD,
        "used": round(current, 6),
        "remaining": round(
            max(0, DAILY_BUDGET_USD - current), 6
        ),
        "allowed": current < DAILY_BUDGET_USD
    }
