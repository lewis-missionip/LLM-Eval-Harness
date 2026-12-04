"""Exercise the evaluation pipeline without credentials or network access."""

import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

from evals.cases import load_cases
from evals.report import render_report
from evals.runner import run_evaluation
from evals.variants import load_variants


def test_evaluation_compares_cited_answer_with_uncited_baseline(tmp_path, monkeypatch):
    """A high rubric score still requires passing the expected-source check."""
    root = Path(__file__).resolve().parents[1]
    case = load_cases(root / "data" / "cases.jsonl")[0]
    config = load_variants(root / "variants.json")
    variants = {variant["target"]: variant for variant in config["variants"]}
    official_url = "https://www.gov.uk" + case["expected_sources"][0]

    # Stand in for the separately installed agent while exercising the real
    # target adapter. The plain model and grader share the fake API client.
    agent_module = ModuleType("govuk_agent.agent")
    agent_module.run_agent = Mock(return_value={
        "answer": f"Apply online. [Read the guidance]({official_url})",
        "stopped": "completed",
        "tool_calls": 1,
        "input_tokens": 100,
        "output_tokens": 20,
    })
    monkeypatch.setitem(sys.modules, "govuk_agent", ModuleType("govuk_agent"))
    monkeypatch.setitem(sys.modules, "govuk_agent.agent", agent_module)

    grade = SimpleNamespace(
        status="completed", output_text='{"score":5,"reason":"Meets the rubric."}'
    )
    baseline_answer = SimpleNamespace(
        status="completed",
        output_text="Apply online.",
        usage=SimpleNamespace(input_tokens=50, output_tokens=5),
    )
    client = Mock()
    client.responses.create.side_effect = [grade, baseline_answer, grade]

    run_dir = tmp_path / "run"
    results = run_evaluation([case], config, client=client, session=object(), run_dir=run_dir)

    # The equally high scores isolate the citation check as the reason the
    # baseline fails. Also check the saved JSONL matches the in-memory data.
    by_name = {result["variant"]: result for result in results}
    agent = by_name[variants["govuk_agent"]["name"]]
    baseline = by_name[variants["plain"]["name"]]
    assert agent["score"] == baseline["score"] == 5
    assert agent["cited_urls"] == [official_url]
    assert agent["passed"] is True
    assert baseline["checks"]["cites_expected_source"] is False
    assert baseline["passed"] is False
    saved = (run_dir / "results.jsonl").read_text(encoding="utf-8")
    assert [json.loads(line) for line in saved.splitlines()] == results
    report = render_report(results)
    assert f"| {agent['variant']} | 1 | 0 | 100.0% |" in report
    assert f"| {baseline['variant']} | 1 | 0 | 0.0% |" in report
