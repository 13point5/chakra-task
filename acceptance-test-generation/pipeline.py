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
from pathlib import Path

import anthropic
import httpx

BASE_DIR = Path(__file__).parent
DEFAULT_TEST_RUNNER_BASE_URL = "http://localhost:8083"

TASK_CONFIGS = {
    "wiki": {
        "name": "wiki application",
        "run_test_route": "/run-test",
        "run_test_completed_route": "/run-test-completed",
        "additional_context": """\
The seed data already contains a page called "Meeting Notes" (page-3) with:
- Title: "Meeting Notes"
- Icon: "📝"
- isFavorite: true
- It is a subpage of "Engineering" (page-2)

Your verification function must account for this pre-existing state. Do NOT check
for the mere existence of "Meeting Notes" — it already exists. Instead, check for
the SPECIFIC CHANGES requested in the specification above.
""",
    },
    "tracker": {
        "name": "project tracker application",
        "run_test_route": "/run-test-tracker",
        "run_test_completed_route": "/run-test-completed-tracker",
        "additional_context": "",
    },
}


def _load_task_assets(task: str) -> tuple[str, str, dict]:
    task_dir = BASE_DIR / task
    helpers_code = (task_dir / "helpers.py").read_text(encoding="utf-8")
    example_fn = (task_dir / "example_test.py").read_text(encoding="utf-8")
    request_spec = json.loads((task_dir / "request_spec.json").read_text(encoding="utf-8"))
    return helpers_code, example_fn, request_spec


def _build_user_prompt(request_spec: dict, additional_context: str) -> str:
    user_prompt = f"""\
## Request Specification

{json.dumps(request_spec, indent=2)}
"""

    if additional_context:
        user_prompt += f"""
## Important Context

{additional_context.strip()}
"""

    return user_prompt


def _build_test_runner_url(base_url: str, route: str) -> str:
    return f"{base_url.rstrip('/')}{route}"


def run_pipeline(task: str):
    task_config = TASK_CONFIGS.get(task)
    if not task_config:
        supported_tasks = ", ".join(sorted(TASK_CONFIGS))
        print(f"Error: Unsupported task '{task}'. Supported tasks: {supported_tasks}")
        sys.exit(1)

    helpers_code, example_fn, request_spec = _load_task_assets(task)
    test_runner_base_url = os.environ.get(
        "TEST_RUNNER_BASE_URL", DEFAULT_TEST_RUNNER_BASE_URL
    )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY not set")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    user_prompt = _build_user_prompt(request_spec, task_config["additional_context"])

    print("Calling LLM...")
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        system=f'You are a QA verification generator. You write Python functions that check\nwhether an AI assistant fulfilled a user request correctly in a {task_config["name"]}.\n\nA verification function:\n- Takes (db, final_answer) where db is a database client with .backend("{task}")\n- Returns a dict: {{"score": 0.0 or 1.0, "metadata": {{"passed_checks": [...], "failed_checks": [...]}}}}\n- Score 0.0 means the request was NOT fulfilled. Score 1.0 means the request WAS fulfilled correctly.\n- Uses [PASS] prefix for passed checks and [FAIL] prefix for failed checks.\n\nThe server prepends standard imports, TypedDict definitions, and the helpers\nlibrary to your function before executing it. Do NOT include imports.\n\n## Available Helpers API\n\n```python\n{helpers_code}\n```\n\n## Example\n\n```python\n{example_fn}\n```\n\n## Output Format\n\nRespond with a JSON object:\n```json\n{{\n  "function_name": "check_request",\n  "function_code": "def check_request(db, final_answer):\\n    ..."\n}}\n```\n\nThe function_code must be a complete Python function. Do not include imports\nor type definitions — those are prepended automatically.',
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

    run_test_endpoint = _build_test_runner_url(
        test_runner_base_url, task_config["run_test_route"]
    )
    run_test_completed_endpoint = _build_test_runner_url(
        test_runner_base_url, task_config["run_test_completed_route"]
    )

    print(f"Calling {run_test_endpoint}...")
    try:
        resp = httpx.post(
            run_test_endpoint,
            json={
                "function_code": function_code,
                "function_name": function_name,
                "final_answer": "",
            },
            timeout=30,
        )
    except httpx.ConnectError:
        print("Error: Could not connect. Is the server running on localhost:8083?")
        sys.exit(1)
    body = resp.json()
    print(f"Status: {resp.status_code}")
    print(json.dumps(body, indent=2))

    print(f"\nCalling {run_test_completed_endpoint}...")
    resp2 = httpx.post(
        run_test_completed_endpoint,
        json={"function_code": function_code, "function_name": function_name, "final_answer": ""},
        timeout=30,
    )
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
        print(
            f"\nNOT CONVERGED: initial={initial_score} (want 0.0), completed={completed_score} (want 1.0)"
        )


if __name__ == "__main__":
    run_pipeline(sys.argv[1] if len(sys.argv) > 1 else "wiki")
