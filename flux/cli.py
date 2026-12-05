"""Command line entry point."""
import argparse
import sys

from flux.core import Settings, analyze, money, overview, read_input
from flux.export import export_files
from flux.sample import write_sample


def main(argv=None):
    parser = argparse.ArgumentParser(description="Flux Commentary Copilot — local variance analysis")
    sub = parser.add_subparsers(dest="command", required=True)
    sample = sub.add_parser("sample", help="Generate entirely synthetic CSV and XLSX inputs")
    sample.add_argument("--output", default="samples")
    run = sub.add_parser("analyze", help="Compare actuals and budget; rules-only unless --llm is supplied")
    run.add_argument("input")
    run.add_argument("--current", required=True)
    run.add_argument("--prior", required=True)
    run.add_argument("--absolute", type=float, default=25000)
    run.add_argument("--percent", type=float, default=0.05, help="Ratio: 0.05 = 5%%")
    run.add_argument("--threshold-mode", choices=["both", "either"], default="both")
    run.add_argument("--convention", choices=["normal", "debit-positive"], default="normal")
    run.add_argument("--output", default="outputs")
    run.add_argument("--llm", action="store_true", help="Send material rows to the configured API")
    run.add_argument("--model")
    args = parser.parse_args(argv)
    try:
        if args.command == "sample":
            df = write_sample(args.output)
            print(f"Generated {len(df)} synthetic rows in {args.output}")
            return 0
        settings = Settings(args.current, args.prior, args.absolute, args.percent, args.threshold_mode, args.convention)
        result = analyze(read_input(args.input), settings)
        # Save the rules deliverable before any optional external operation.
        export_files(result, settings, args.output)
        if args.llm:
            from flux.llm import draft_optional
            narrative = draft_optional(result, args.model)
            export_files(result, settings, args.output, narrative)
        totals = overview(result)
        print(f"{args.current}: revenue {money(totals['current']['revenue'])}; "
              f"reported P&L result {money(totals['current']['result'])}")
        print(f"{result.material.sum()} of {len(result)} account/department rows are material.")
        print(f"Saved Excel, CSV and JSON to {args.output}")
        return 0
    except (ValueError, OSError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
