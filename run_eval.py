"""Command-line entry point for running the evaluation harness."""

import argparse
import sys
from datetime import datetime, timezone
from itertools import cycle
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

from evals.cases import load_cases
from evals.report import render_report
from evals.runner import run_evaluation
from evals.variants import load_variants


def show_progress(stop: Event, trial_count: int) -> None:
    """Animate a single stderr line until the caller signals completion."""
    label = f"Running {trial_count} trial{'s' if trial_count != 1 else ''}"
    # Wait on the event so the thread wakes immediately when the run ends.
    for frame in cycle("|/-\\"):
        print(f"\r{frame} {label}", end="", file=sys.stderr, flush=True)
        if stop.wait(0.15):
            break

    # Erase the spinner line before the CLI prints its final output.
    print("\r" + " " * (len(label) + 2) + "\r", end="", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, run the selected trials, and write the report.

    Pass an argument list for tests or leave it unset to read the command
    line. Return zero after writing the run artifacts. Invalid arguments
    and configuration exit through argparse with an error message.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("data/cases.jsonl"))
    parser.add_argument("--category", help="Run cases in this category.")
    parser.add_argument("--only", help="Run only this named variant.")
    parser.add_argument("--limit", type=int, help="Maximum cases per selected variant.")
    args = parser.parse_args(argv)

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")
    try:
        cases = load_cases(args.cases)
        config = load_variants("variants.json")
    except (OSError, ValueError) as error:
        parser.error(str(error))

    # Apply the category before taking the limit so it counts matching cases.
    if args.category is not None:
        cases = [case for case in cases if case["category"] == args.category]
    if not cases:
        parser.error("no cases match the selection")
    if args.limit is not None:
        cases = cases[:args.limit]
    if args.only is not None:
        variants = [variant for variant in config["variants"] if variant["name"] == args.only]
        if not variants:
            parser.error(f"unknown variant: {args.only!r}")
        config = {**config, "variants": variants}

    # Load client libraries after argument validation so --help and input
    # errors work before runtime dependencies or credentials are installed.
    from dotenv import load_dotenv
    from openai import OpenAI
    from requests import Session

    load_dotenv(dotenv_path=".env", override=False)
    # Use UTC for sortable run names and a random suffix for runs started
    # within the same second. The runner creates the directory exclusively.
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path("results") / f"{timestamp}-{uuid4().hex[:8]}"
    with OpenAI() as client, Session() as session:
        # Keep carriage returns out of redirected logs and automated runs.
        stop = Event()
        spinner = None
        if sys.stderr.isatty():
            trial_count = len(cases) * len(config["variants"])
            spinner = Thread(target=show_progress, args=(stop, trial_count), daemon=True)
            spinner.start()
        try:
            results = run_evaluation(cases, config, client=client, session=session, run_dir=run_dir)
        finally:
            # Clean up the terminal on success, errors, and keyboard interrupts.
            if spinner is not None:
                stop.set()
                spinner.join()

    (run_dir / "report.md").write_text(render_report(results), encoding="utf-8")
    print(f"Results: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
