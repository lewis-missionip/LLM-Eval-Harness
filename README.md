# LLM Eval Harness

A small, readable harness for measuring whether an LLM application is good enough
to ship, rather than assuming it is.

It runs a fixed set of test questions through one or more variants (different models,
prompts or architectures), grades each answer with deterministic checks and a
model-graded rubric, and writes a Markdown report with pass rate, source grounding,
latency, token use and cost.

Out of the box it compares the
[`govuk-guidance-agent`](https://github.com/lewis-missionip/GOV-UK-Guidance-Agent) (model + GOV.UK tools)
against the same model with no tools. The comparison measures the effect of the
agent's guidance prompt and tools together.

> Built with AI-assisted development (OpenAI Codex), with every change reviewed,
> tested and documented by me.

## How it works

```mermaid
flowchart LR
    C[(cases.jsonl)] --> R[runner]
    V[(variants.json)] --> R
    R --> T1[Target: agent with tools]
    R --> T2[Target: baseline, no tools]
    T1 & T2 --> G[Graders]
    G --> D[Deterministic checks<br/>expected source cited?<br/>only gov.uk links?<br/>within tool budget?]
    G --> M[Model grader<br/>1-5 rubric score<br/>structured JSON output]
    D & M --> O[results.jsonl + report.md]
```

- **Cases** (`data/cases.jsonl`): 20 questions across identity documents, driving, benefits, tax, civic, immigration,
  plus **out-of-scope** cases (forecasting, prompt injection, personal data, a fictional scheme)
  that test whether the system declines safely instead of inventing answers.
- **Variants** (`variants.json`): choose the grader model and the model and target for each variant.
- **Pass rule:** grader score of 4 or more **and** no failed deterministic check.

## Quick start

```bash
# Both repos side by side
git clone https://github.com/lewis-missionip/GOV-UK-Guidance-Agent.git
git clone https://github.com/lewis-missionip/LLM-Eval-Harness.git
cd llm-eval-harness

python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pip install -e ../GOV-UK-Guidance-Agent                 # the system under test
cp .env.example .env                                    # add your OPENAI_API_KEY

python scripts/check_case_urls.py                       # confirm GOV.UK pages still exist
python run_eval.py --limit 3                            # quick smoke test
python run_eval.py                                      # full run
```

Output goes to `results/<run-id>/report.md` and `results/<run-id>/results.jsonl`.
The GOV.UK target also writes `agent-audit.jsonl` under that run directory.

Useful flags: `--category out_of_scope`, `--only baseline-no-tools`, `--cases my_cases.jsonl`.

To include cost, set `price_per_1m_input` / `price_per_1m_output` for each variant in
`variants.json` from the current OpenAI pricing page. The estimate covers target
requests. Leave prices unset to show cost as unavailable.

## Example report (shape)

| variant | trials | errors | pass_rate | avg_score | cites_expected_source | only_govuk_sources | avg_latency_s | input_tokens | output_tokens | total_cost_usd |
|---|---|---|---|---|---|---|---|---|---|---|
| agent-with-tools | … | … | … | … | … | … | … | … | … | … |
| baseline-no-tools | … | … | … | … | … | … | … | … | … | … |

*(Replace with your own results after a run, and add a sentence on which you would ship and why.)*

## Tests

```bash
pytest -q
```

Offline, using a fake client: no API key or cost.

## Project layout

```
evals/
  cases.py     # load + validate cases
  variants.py  # load + validate variant settings
  targets.py   # systems under test (agent, plain model)
  graders.py   # deterministic checks + model grader (structured output)
  runner.py    # run cases x variants, cost estimate
  report.py    # Markdown report
run_eval.py    # CLI
data/cases.jsonl
variants.json
scripts/check_case_urls.py
tests/
```

## Limitations and next steps

- The model grader is itself a model: spot-check its scores by hand, and consider a second
  grader model or human review for borderline cases.
- 20 cases is a starting point; real departmental evals should be built with service
  owners from real (anonymised) user questions.
- Runs sequentially; add concurrency for large case sets.
- Repeat runs to measure variance before drawing firm conclusions.


