"""Local command line entry point for FORGE."""

import argparse
import json
from collections.abc import Sequence

from forge.demo import build_demo_graph


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="forge")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Run the deterministic FOR-001 graph demo")
    demo.add_argument("proposal", help="Synthetic tool name")
    demo.add_argument(
        "--reject",
        action="store_true",
        help="Simulate a failed check instead of a passed check",
    )
    args = parser.parse_args(argv)

    if not args.proposal.strip():
        demo.error("proposal must contain non-whitespace characters")

    graph = build_demo_graph()
    result = graph.invoke(
        {
            "proposal": args.proposal,
            "simulated_check_passes": not args.reject,
            "outcome": "",
        }
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
