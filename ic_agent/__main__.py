
import sys

from ic_agent.cost_report import print_cost_report
from ic_agent.budget import budget_status


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m ic_agent [daily|execute|status|cost]")
        return

    command = sys.argv[1]

    if command == "cost":
        print_cost_report()

    elif command == "budget":
        print(budget_status())

    elif command == "daily":
        from ic_agent.engine import run_daily
        run_daily()

    elif command == "execute":
        from ic_agent.engine import run_execute
        run_execute()

    elif command == "status":
        from ic_agent.engine import show_status
        show_status()

    else:
        print("Unknown command:", command)


if __name__ == "__main__":
    main()
