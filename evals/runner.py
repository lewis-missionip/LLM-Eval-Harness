"""Run evaluation cases and collect the measurements used in the report."""

import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .graders import (
    cites_expected_source,
    extract_cited_urls,
    grade_answer,
    only_govuk_sources,
    passes_evaluation,
    within_tool_budget,
)
from .targets import run_govuk_target, run_plain_target


def estimate_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    price_per_1m_input: int | float | None,
    price_per_1m_output: int | float | None,
) -> float | None:
    """Estimate target model cost in USD from token counts and per-million rates.

    Return None if either token count or either rate is unavailable. The target
    supplies token counts, and the variant loader validates the rates. Grader
    usage is outside this estimate.
    """
    # Both sides of the calculation need known usage and pricing. Treat a
    # missing value as unknown so it cannot silently understate the total.
    if (
        input_tokens is None
        or output_tokens is None
        or price_per_1m_input is None
        or price_per_1m_output is None
    ):
        return None

    # Apply the input and output rates separately. Keep the result unrounded
    # so the report can sum small per-case costs before formatting the total.
    input_cost = input_tokens * price_per_1m_input / 1_000_000
    output_cost = output_tokens * price_per_1m_output / 1_000_000
    return input_cost + output_cost


def run_case(
    case: dict,
    variant: dict,
    *,
    client,
    grader_model: str,
    session,
    run_dir: Path,
) -> dict:
    """Evaluate one validated case and variant and return a JSON-ready record.

    Use the supplied model client for target and grader requests, and the HTTP
    session and run directory for GOV.UK retrieval and audit logging. Target
    and grading errors propagate so a caller can record them separately.
    """
    # Measure only the system under test. Grading time would make the
    # latency comparison depend on the grader as well as the target.
    started = perf_counter()
    if variant["target"] == "govuk_agent":
        # Each invocation gets its own ID, including retries of the same case.
        target_result = run_govuk_target(
            client,
            variant["model"],
            case["question"],
            session=session,
            run_dir=run_dir,
            session_id=uuid4().hex,
        )
    else:
        # The variant loader restricts target names to govuk_agent and plain.
        target_result = run_plain_target(client, variant["model"], case["question"])
    latency_s = perf_counter() - started

    answer = target_result["answer"]
    cited_urls = extract_cited_urls(answer)
    checks = {
        "cites_expected_source": cites_expected_source(cited_urls, case["expected_sources"]),
        "only_govuk_sources": only_govuk_sources(cited_urls),
        "within_tool_budget": within_tool_budget(
            target_result["tool_calls"], variant.get("max_tool_calls")
        ),
    }
    # Grade every usable answer, even when a deterministic check has failed,
    # so the report can still compare rubric scores across variants.
    score, reason = grade_answer(
        client, grader_model, case["question"], case["reference"], answer
    )
    return {
        **target_result,
        "case_id": case["id"],
        "category": case["category"],
        "variant": variant["name"],
        "cited_urls": cited_urls,
        "checks": checks,
        "score": score,
        "reason": reason,
        "passed": passes_evaluation(score, checks),
        "latency_s": latency_s,
        "cost_usd": estimate_cost(
            target_result["input_tokens"],
            target_result["output_tokens"],
            variant.get("price_per_1m_input"),
            variant.get("price_per_1m_output"),
        ),
    }


def run_evaluation(
    cases: list[dict],
    config: dict,
    *,
    client,
    session,
    run_dir: Path,
) -> list[dict]:
    """Run every selected variant against every selected case, sequentially.

    The caller supplies validated cases and configuration, a model client,
    an HTTP session, and a new output directory. Write one JSON object per
    trial to results.jsonl and return the same records for report generation.
    Trial errors become error records. Directory and output errors propagate.
    """
    # Keep each invocation's results and agent audit log together. Refuse to
    # reuse an existing run directory so a retry cannot overwrite earlier data.
    run_dir.mkdir(parents=True, exist_ok=False)
    results = []
    with (run_dir / "results.jsonl").open("x", encoding="utf-8", newline="\n") as output:
        for variant in config["variants"]:
            for case in cases:
                try:
                    result = run_case(
                        case,
                        variant,
                        client=client,
                        grader_model=config["grader_model"],
                        session=session,
                        run_dir=run_dir,
                    )
                except Exception as error:
                    # Preserve the trial identity for the report. Exception
                    # messages may contain request details, so store only the
                    # type. An execution error has no pass or rubric result.
                    result = {
                        "case_id": case["id"],
                        "category": case["category"],
                        "variant": variant["name"],
                        "error_type": type(error).__name__,
                    }

                # Save the rates used for this run alongside the measurements.
                # Include them on error records too so a report can show the
                # configured rates even if every trial for a variant failed.
                result["price_per_1m_input"] = variant.get("price_per_1m_input")
                result["price_per_1m_output"] = variant.get("price_per_1m_output")

                # Flush each record so completed trials remain readable if
                # a later trial is interrupted. Let write failures surface.
                output.write(json.dumps(result, ensure_ascii=False) + "\n")
                output.flush()
                results.append(result)

    return results
