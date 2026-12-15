from collections import defaultdict

from ic_agent.usage import load_usage
from ic_agent.budget import budget_status


def generate_cost_report():
    records = load_usage()["records"]

    agent_cost = defaultdict(float)
    project_cost = defaultdict(float)
    model_cost = defaultdict(float)

    total_tokens = 0
    total_cost = 0.0

    for r in records:
        cost = float(r.get("total_cost", 0))

        agent_cost[r["agent"]] += cost
        project_cost[r["project"]] += cost
        model_cost[r["model"]] += cost

        total_tokens += int(r.get("total_tokens", 0))
        total_cost += cost

    return {
        "total_tokens": total_tokens,
        "total_cost": round(total_cost, 6),
        "agent_cost": dict(agent_cost),
        "project_cost": dict(project_cost),
        "model_cost": dict(model_cost),
        "today_budget": budget_status()
    }


def print_cost_report():
    report = generate_cost_report()

    print("\n========== API COST REPORT ==========")
    print("Total Tokens:", report["total_tokens"])
    print("Total Cost USD:", report["total_cost"])

    print("\n--- Agent Cost ---")
    for name, cost in report["agent_cost"].items():
        print(f"{name}: ${cost:.6f}")

    print("\n--- Project Cost ---")
    for name, cost in report["project_cost"].items():
        print(f"{name}: ${cost:.6f}")

    print("\n--- Model Cost ---")
    for name, cost in report["model_cost"].items():
        print(f"{name}: ${cost:.6f}")

    print("\n--- Today's Budget ---")
    print(report["today_budget"])
