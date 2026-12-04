"""Run the systems under test and collect their answers and usage."""

from pathlib import Path


def run_plain_target(client, model: str, question: str) -> dict:
    """Ask the baseline model a question and return its answer and usage.

    The caller supplies an initialized Responses API client, model name, and
    case question. Return the answer, tool-call count, and input and output
    token counts. Missing token counts are represented by None. Incomplete or
    empty responses raise ValueError, and client errors propagate.
    """
    # Send the same question the agent receives. Omit tool definitions so
    # this baseline answers without access to the agent's GOV.UK tools.
    response = client.responses.create(
        model=model,
        input=question,
        store=False,
    )
    if response.status != "completed":
        raise ValueError(f"Baseline response did not complete: {response.status}")
    if not response.output_text.strip():
        raise ValueError("Baseline response contained no answer text")

    # Missing usage is distinct from zero tokens. The runner needs that
    # distinction to avoid reporting a zero cost when usage is unknown.
    usage = response.usage
    return {
        "answer": response.output_text,
        "tool_calls": 0,
        "input_tokens": usage.input_tokens if usage is not None else None,
        "output_tokens": usage.output_tokens if usage is not None else None,
    }


def run_govuk_target(
    client, model: str, question: str, *, session, run_dir: Path, session_id: str
) -> dict:
    """Run one case through the installed GOV.UK agent and return its result.

    The caller supplies the model client, HTTP session, existing run directory,
    and a unique audit session ID. The result includes the answer, tool-call
    count, token counts, and agent stop reason. Raise ValueError if the agent
    stops without a usable answer. Import and execution errors propagate.
    """
    # Import only when this target runs so baseline-only evaluations can run
    # without the companion project installed.
    from govuk_agent.agent import run_agent

    result = run_agent(
        question,
        client=client,
        model=model,
        session=session,
        notes_dir=run_dir / "notes",
        log_path=run_dir / "agent-audit.jsonl",
        session_id=session_id,
        # Evaluations run unattended. Deny note writes even if a test case
        # asks for one, while leaving the agent's retrieval tools available.
        approve=lambda tool_name, arguments: False,
    )

    # The agent has its own execution limit. The harness grades the observed
    # tool-call count against the variant budget after the target returns.
    if result["stopped"] != "completed" or not result["answer"].strip():
        raise ValueError(f"GOV.UK agent returned no usable answer: {result['stopped']}")

    return result
