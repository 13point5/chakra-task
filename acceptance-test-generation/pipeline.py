"""Pipeline for generating verification functions via LLM.

Usage:
    export ANTHROPIC_API_KEY=sk-ant-...
    uv run python pipeline.py
"""

import ast
import json
import os
import re
import sys
from datetime import datetime

import anthropic
import httpx

helpers_code = open("wiki/helpers.py").read()
example_fn = open("wiki/example_test.py").read()
template_spec = json.loads(open("wiki/request_spec.json").read())


def run_wiki_pipeline():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY not set")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    user_prompt = f"""\
## Request Specification

{json.dumps(template_spec, indent=2)}

## Important Context

The seed data already contains a page called "Meeting Notes" (page-3) with:
- Title: "Meeting Notes"
- Icon: "📝"
- isFavorite: true
- It is a subpage of "Engineering" (page-2)

Your verification function must account for this pre-existing state. Do NOT check
for the mere existence of "Meeting Notes" — it already exists. Instead, check for
the SPECIFIC CHANGES requested in the specification above.
"""

    print("Calling LLM...")
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        system=f"You are a QA verification generator. You write Python functions that check\nwhether an AI assistant fulfilled a user request correctly in a wiki application.\n\nA verification function:\n- Takes (db, final_answer) where db is a database client with .backend(\"wiki\")\n- Returns a dict: {{\"score\": 0.0 or 1.0, \"metadata\": {{\"passed_checks\": [...], \"failed_checks\": [...]}}}}\n- Score 0.0 means the request was NOT fulfilled. Score 1.0 means the request WAS fulfilled correctly.\n- Uses [PASS] prefix for passed checks and [FAIL] prefix for failed checks.\n\nThe server prepends standard imports, TypedDict definitions, and the helpers\nlibrary to your function before executing it. Do NOT include imports.\n\n## Available Helpers API\n\n```python\n{helpers_code}\n```\n\n## Example\n\n```python\n{example_fn}\n```\n\n## Output Format\n\nRespond with a JSON object:\n```json\n{{\n  \"function_name\": \"check_template\",\n  \"function_code\": \"def check_template(db, final_answer):\\n    ...\"\n}}\n```\n\nThe function_code must be a complete Python function. Do not include imports\nor type definitions — those are prepended automatically.",
        messages=[{"role": "user", "content": user_prompt}],
    )
    raw_text = response.content[0].text
    print(f"LLM response length: {len(raw_text)} chars")

    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw_text, re.DOTALL)
    if match:
        parsed = json.loads(match.group(1))
    else:
        parsed = json.loads(raw_text)
    function_name = parsed["function_name"]
    function_code = parsed["function_code"]

    tree = ast.parse(function_code)
    func_names = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    if function_name not in func_names:
        print(f"Function '{function_name}' not found. Found: {func_names}")
        sys.exit(1)
    print(f"Generated function: {function_name}")

    print("Calling /run-test...")
    try:
        resp = httpx.post("http://localhost:8083/run-test",
            json={"function_code": function_code, "function_name": function_name, "final_answer": ""},
            timeout=30)
    except httpx.ConnectError:
        print("Error: Could not connect. Is the server running on localhost:8083?")
        sys.exit(1)
    body = resp.json()
    print(f"Status: {resp.status_code}")
    print(json.dumps(body, indent=2))

    print("\nCalling /run-test-completed...")
    resp2 = httpx.post("http://localhost:8083/run-test-completed",
        json={"function_code": function_code, "function_name": function_name, "final_answer": ""},
        timeout=30)
    body2 = resp2.json()
    print(f"Status: {resp2.status_code}")
    print(json.dumps(body2, indent=2))

    initial_score = body.get("score", -1)
    completed_score = body2.get("score", -1)
    if initial_score == 0.0 and completed_score == 1.0:
        print("\nSUCCESS!")
        os.makedirs("output", exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        outpath = f"output/{function_name}_{timestamp}.py"
        with open(outpath, "w") as f:
            f.write(function_code)
        print(f"Wrote {outpath}")
    else:
        print(f"\nNOT CONVERGED: initial={initial_score} (want 0.0), completed={completed_score} (want 1.0)")


if __name__ == "__main__":
    run_wiki_pipeline()
