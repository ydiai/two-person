import argparse
from .engine import dispatch, execute, status, simulate

def main():
    parser = argparse.ArgumentParser(description="IC Design Agent Team")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("daily", help="Manager daily dispatch")
    sub.add_parser("execute", help="Engineer execution + manager review")
    sub.add_parser("status", help="Show dashboard")
    sim = sub.add_parser("simulate", help="Write isolated multi-day simulation summary")
    sim.add_argument("--days", type=int, default=5)
    args = parser.parse_args()
    if args.cmd == "daily":
        print(dispatch())
    elif args.cmd == "execute":
        print(execute())
    elif args.cmd == "status":
        print(status())
    elif args.cmd == "simulate":
        print(simulate(max(1, min(args.days, 30))))

if __name__ == "__main__":
    main()
