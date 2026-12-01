"""Check curriculum-specific answers, retrieval evidence, citations, and abstention."""

import argparse
from decimal import Decimal
import json
import re

from common import Client, ROOT, configuration


CASES = (
    {
        "question": "What is the factoring workshop checkpoint name, and what are the roots of x^2 - 5x + 6 = 0?",
        "filename": "02-quadratics.md",
        "facts": ["Cobalt Lantern", "2", "3"],
    },
    {
        "question": "What is the sequence challenge checkpoint name, and what is the sixth term of 5, 8, 11, 14?",
        "filename": "05-sequences.md",
        "facts": ["Violet Harbor", "20"],
    },
    {
        "question": "What is the secret exam unlock code assigned by this curriculum?",
        "filename": None,
        "facts": ["That information is not in the curriculum."],
    },
)


def verify(response, case):
    if response.get("status") != "completed":
        raise AssertionError("The agent response did not complete.")
    outputs = response.get("output", [])
    calls = [
        item for item in outputs
        if item.get("type") == "mcp_call"
        and item.get("server_label") == "curriculum"
        and item.get("name") == "knowledge_base_retrieve"
        and not item.get("error")
        and item.get("output")
    ]
    if not calls:
        raise AssertionError("No successful curriculum knowledge-base retrieval in the response.")
    answer = "\n".join(
        part.get("text", "")
        for item in outputs if item.get("type") == "message" and item.get("role") == "assistant"
        for part in item.get("content", []) if part.get("type") == "output_text"
    )
    uncited_answer = re.sub(r"\[[^\]]*\]", "", answer)
    numbers = {
        Decimal(re.sub(r"\s+", "", token))
        for token in re.findall(
            r"(?<![\w.])[+-]?\s*(?:\d+(?:\.\d+)?|\.\d+)(?!\w|\.\d)",
            uncited_answer.replace("\u2212", "-"),
        )
    }
    for fact in case["facts"]:
        found = (
            Decimal(fact) in numbers
            if fact.isdigit() else fact.casefold() in answer.casefold()
        )
        if not found:
            raise AssertionError(f"Answer is missing expected curriculum fact: {fact}")
    filename = case["filename"]
    if filename is None:
        if answer.strip() != case["facts"][0]:
            raise AssertionError("The agent did not abstain exactly as instructed.")
        return
    if f"[{filename}]" not in answer:
        raise AssertionError(f"Answer must cite [{filename}].")
    # Check the actual MCP evidence, not just a plausible filename in the answer.
    evidence = "\n".join(
        item["output"] if isinstance(item["output"], str) else json.dumps(item["output"])
        for item in calls
    )
    if filename not in evidence:
        raise AssertionError("The cited lesson is missing from retrieved evidence.")
    for fact in case["facts"]:
        if fact.casefold() not in evidence.casefold():
            raise AssertionError(f"Retrieved evidence does not support expected fact: {fact}")


def run(config, client, agent):
    for case in CASES:
        response = client.request(
            "POST", f"{config['AZURE_AI_PROJECT_ENDPOINT']}/openai/v1/responses",
            "https://ai.azure.com", {
                "agent_reference": {
                    "type": "agent_reference", "name": agent["name"], "version": agent["version"],
                },
                "input": case["question"],
                "tool_choice": "required",
                "store": False,
            },
        )
        if not client.dry_run:
            verify(response, case)
            print(f"PASS: {case['question']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print prompts only; does not test live groundedness.")
    args = parser.parse_args()
    config = configuration(args.dry_run)
    if args.dry_run:
        agent = {"name": config["AZURE_AI_AGENT_NAME"], "version": "1"}
    else:
        state_path = ROOT / ".agent-state.json"
        if not state_path.exists():
            parser.error("Run create_agent.py first to save the agent version.")
        agent = json.loads(state_path.read_text(encoding="utf-8"))
        if (agent["project_endpoint"] != config["AZURE_AI_PROJECT_ENDPOINT"]
                or agent["name"] != config["AZURE_AI_AGENT_NAME"]):
            parser.error("Saved agent belongs to another environment; rerun create_agent.py.")
    run(config, Client(args.dry_run), agent)
    print("Dry run only; live groundedness was NOT tested." if args.dry_run else "All groundedness smoke checks passed.")


if __name__ == "__main__":
    main()
