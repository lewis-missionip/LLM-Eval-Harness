"""Summarize evaluation records as a Markdown report."""

from collections import defaultdict
from statistics import mean


def render_report(results: list[dict]) -> str:
    """Return a Markdown summary of the runner's successful and error records.

    Pass rate uses all attempted trials. Scores and check rates use available
    grades and applicable checks respectively. Render unavailable metrics as
    an em dash and return text ready for the caller to write as UTF-8.
    """
    by_variant = defaultdict(list)
    for result in results:
        by_variant[result["variant"]].append(result)

    lines = [
        "# Evaluation report",
        "",
        "Pass rate uses all attempted trials. Citation rates use applicable checks.",
        "Latency, tokens, and costs describe the target model.",
        "",
        "| variant | trials | errors | pass_rate | avg_score | cites_expected_source | only_govuk_sources | avg_latency_s | input_tokens | output_tokens | total_cost_usd |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    unavailable = "—"
    for variant, trials in by_variant.items():
        graded = [trial for trial in trials if "error_type" not in trial]
        pass_rate = sum(trial["passed"] for trial in graded) / len(trials)
        avg_score = f"{mean(trial['score'] for trial in graded):.2f}" if graded else unavailable
        latency = f"{mean(trial['latency_s'] for trial in graded):.3f}" if graded else unavailable

        # Exclude skipped checks from the denominator. A False result is
        # still an observed check and must contribute to the rate.
        citation_rates = []
        for name in ("cites_expected_source", "only_govuk_sources"):
            checks = [trial["checks"][name] for trial in graded]
            applicable = [check for check in checks if check is not None]
            citation_rates.append(
                f"{mean(applicable):.1%}" if applicable else unavailable
            )

        # Show a total only when every trial reported the measurement.
        # Summing the available subset could understate the variant's usage.
        totals = []
        for field, precision in (
            ("input_tokens", ",d"),
            ("output_tokens", ",d"),
            ("cost_usd", ".6f"),
        ):
            values = [trial.get(field) for trial in trials]
            totals.append(
                format(sum(values), precision)
                if all(value is not None for value in values)
                else unavailable
            )

        # Variant names come from configuration. Escape table delimiters so
        # a custom name containing a pipe stays in its own cell.
        label = variant.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")
        cells = [
            label, str(len(trials)), str(len(trials) - len(graded)),
            f"{pass_rate:.1%}", avg_score, *citation_rates, latency, *totals,
        ]
        lines.append("| " + " | ".join(cells) + " |")

    if not results:
        lines.extend(["", "No trials were recorded."])

    return "\n".join(lines) + "\n"
