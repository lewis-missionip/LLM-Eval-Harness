"""Load and validate the questions used by the evaluation harness."""

import json
from pathlib import Path


def load_cases(path: str | Path) -> list[dict]:
    """Return cases in file order from a UTF-8 JSON Lines file.

    Blank lines are skipped. Invalid records raise ValueError with the
    filename and one-based line number. File access errors propagate.
    """
    cases = []
    seen_ids = set()

    # Accept the optional UTF-8 byte-order mark some Windows editors write.
    # The same encoding also reads ordinary UTF-8 files.
    with Path(path).open(encoding="utf-8-sig") as case_file:
        for line_number, line in enumerate(case_file, start=1):
            # Count physical lines before skipping blanks so error locations
            # match the line numbers shown in a text editor.
            if not line.strip():
                continue

            # JSON Lines stores one JSON value per line. Decode each line
            # independently so any syntax error can point to its exact record.
            location = f"{path}:{line_number}"
            try:
                case = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{location}: invalid JSON: {error.msg}") from error

            if not isinstance(case, dict):
                raise ValueError(f"{location}: expected a JSON object")

            # The runner needs an ID and category, the target gets the question,
            # and the grader uses the reference. Reject missing or whitespace-only
            # values here. Preserve the original wording when passing it along.
            for field in ("id", "category", "question", "reference"):
                value = case.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{location}: {field} must be a non-empty string")

            # An empty list means the case requires no citation, as in the
            # out-of-scope cases. A missing field is a data error. Populated
            # lists use paths such as /renew-adult-passport. Reject a leading
            # double slash because it can introduce a hostname.
            sources = case.get("expected_sources")
            if not isinstance(sources, list) or any(
                not isinstance(source, str)
                or not source.startswith("/")
                or source.startswith("//")
                or any(character.isspace() for character in source)
                for source in sources
            ):
                raise ValueError(
                    f"{location}: expected_sources must be a list of GOV.UK paths"
                )

            # A duplicate ID would make results for two different questions
            # ambiguous. Check it before adding the record to the output.
            case_id = case["id"]
            if case_id in seen_ids:
                raise ValueError(f"{location}: duplicate case ID {case_id!r}")

            seen_ids.add(case_id)
            cases.append(case)

    return cases
