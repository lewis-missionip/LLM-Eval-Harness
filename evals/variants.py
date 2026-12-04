"""Load the model and target settings for an evaluation run."""

import json
import math
from pathlib import Path


def load_variants(path: str | Path) -> dict:
    """Read a UTF-8 JSON config and return its grader model and variant records.

    The result preserves variant order and any extra settings. Invalid JSON
    or settings raise ValueError with the filename and affected field. File
    access errors propagate to the caller.
    """
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}:{error.lineno}: invalid JSON: {error.msg}") from error

    if not isinstance(config, dict):
        raise ValueError(f"{path}: expected a JSON object")

    grader_model = config.get("grader_model")
    if not isinstance(grader_model, str) or not grader_model.strip():
        raise ValueError(f"{path}: grader_model must be a non-empty string")

    variants = config.get("variants")
    if not isinstance(variants, list) or not variants:
        raise ValueError(f"{path}: variants must be a non-empty list")

    seen_names = set()
    for index, variant in enumerate(variants):
        location = f"{path}: variants[{index}]"
        if not isinstance(variant, dict):
            raise ValueError(f"{location}: expected a JSON object")

        for field in ("name", "model"):
            value = variant.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{location}: {field} must be a non-empty string")

        # The CLI selects variants by name, and the report groups results by it.
        name = variant["name"]
        if name in seen_names:
            raise ValueError(f"{location}: duplicate variant name {name!r}")
        seen_names.add(name)

        target = variant.get("target")
        if target not in ("govuk_agent", "plain"):
            raise ValueError(f"{location}: target must be govuk_agent or plain")

        # Require an explicit budget for the tool-using target so the grader
        # has a limit to check. Zero is a valid budget. JSON booleans are
        # distinct from numbers even though Python treats bool as an int.
        if target == "govuk_agent" or "max_tool_calls" in variant:
            budget = variant.get("max_tool_calls")
            if type(budget) is not int or budget < 0:
                raise ValueError(f"{location}: max_tool_calls must be a non-negative integer")

        # Missing and null prices both mean cost is unavailable. A price
        # of zero is known and should be retained for the cost calculation.
        for field in ("price_per_1m_input", "price_per_1m_output"):
            price = variant.get(field)
            if price is None:
                continue
            if (
                type(price) not in (int, float)
                or price < 0
                or (type(price) is float and not math.isfinite(price))
            ):
                raise ValueError(f"{location}: {field} must be a finite non-negative number or null")

    return config
