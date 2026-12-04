"""Check that expected source paths in the case file resolve on GOV.UK."""

import argparse
from pathlib import Path

import requests

from evals.cases import load_cases


def main(argv: list[str] | None = None) -> int:
    """Check each distinct case source and print its status.

    Accept an optional --cases path. Return zero when all sources resolve
    to GOV.UK pages, or one when any request fails or resolves elsewhere.
    Invalid arguments or case files are reported through argparse.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("data/cases.jsonl"))
    args = parser.parse_args(argv)
    try:
        cases = load_cases(args.cases)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    # Use case order for readable output and request shared sources once.
    paths = dict.fromkeys(path for case in cases for path in case["expected_sources"])
    failed = 0
    with requests.Session() as session:
        for path in paths:
            url = "https://www.gov.uk" + path
            try:
                # GET follows GOV.UK redirects. Streaming lets us check the
                # status and destination without downloading the page body.
                with session.get(url, timeout=10, stream=True) as response:
                    response.raise_for_status()
                    if not response.url.startswith("https://www.gov.uk/"):
                        print(f"FAIL {url} redirected outside https://www.gov.uk/")
                        failed += 1
                    elif not 200 <= response.status_code < 300:
                        print(f"FAIL {url} HTTP {response.status_code}")
                        failed += 1
                    else:
                        print(f"OK   {url} HTTP {response.status_code}")
            except requests.RequestException as error:
                # Continue so one unavailable page does not hide later failures.
                print(f"FAIL {url} {error}")
                failed += 1

    print(f"Checked {len(paths)} source URL(s). {failed} failed.")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
