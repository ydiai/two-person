
import sys

from ic_agent.cost_report import print_cost_report
from ic_agent.budget import budget_status


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m ic_agent [daily|execute|status|cost|budget]")
        return

    command = sys.argv[1].lower()

    if command == "cost":
        print_cost_report()

    elif command == "budget":
        print(budget_status())

    elif command == "daily":
        from ic_agent.engine import dispatch

        result = dispatch()
        print(result)

    elif command == "execute":
        from ic_agent.engine import execute

        result = execute()
        print(result)

    elif command == "status":
        from ic_agent.engine import status

        print(status())

    else:
        print(f"Unknown command: {command}")
        print("Available commands: daily, execute, status, cost, budget")


if __name__ == "__main__":
    main()
