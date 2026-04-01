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
from typing import Any

import anthropic
import httpx
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

BASE_DIR = Path(__file__).parent
DEFAULT_TEST_RUNNER_BASE_URL = "http://localhost:8083"
DEFAULT_MAX_ITERATIONS = 5
DEFAULT_CALL_RETRY_ATTEMPTS = 3
REQUEST_TIMEOUT_SECONDS = 30
MODEL_NAME = "claude-sonnet-4-20250514"
MAX_FEEDBACK_TEXT_CHARS = 6000

LLM_RETRYABLE_EXCEPTIONS = (
    anthropic.APIConnectionError,
    anthropic.APITimeoutError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
)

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


def _load_task_assets(task: str) -> tuple[str, str, dict[str, Any]]:
    task_dir = BASE_DIR / task
    helpers_code = (task_dir / "helpers.py").read_text(encoding="utf-8")
    example_fn = (task_dir / "example_test.py").read_text(encoding="utf-8")
    request_spec = json.loads((task_dir / "request_spec.json").read_text(encoding="utf-8"))
    return helpers_code, example_fn, request_spec


def _build_user_prompt(request_spec: dict[str, Any], additional_context: str) -> str:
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


def _build_system_prompt(
    task: str, task_name: str, helpers_code: str, example_fn: str
) -> str:
    return f"""\
You are a QA verification generator. You write Python functions that check
whether an AI assistant fulfilled a user request correctly in a {task_name}.

A verification function:
- Takes (db, final_answer) where db is a database client with .backend("{task}")
- Returns a dict: {{"score": 0.0 or 1.0, "metadata": {{"passed_checks": [...], "failed_checks": [...]}}}}
- Score 0.0 means the request was NOT fulfilled. Score 1.0 means the request WAS fulfilled correctly.
- Uses [PASS] prefix for passed checks and [FAIL] prefix for failed checks.

The server prepends standard imports, TypedDict definitions, and the helpers
library to your function before executing it. Do NOT include imports.

## Available Helpers API

```python
{helpers_code}
```

## Example

```python
{example_fn}
```

## Output Format

Respond with a JSON object:
```json
{{
  "function_name": "check_request",
  "function_code": "def check_request(db, final_answer):\\n    ..."
}}
```

The function_code must be a complete Python function. Do not include imports
or type definitions — those are prepended automatically."""


def _build_test_runner_url(base_url: str, route: str) -> str:
    return f"{base_url.rstrip('/')}{route}"


def _call_with_retries(
    fn,
    retry_attempts: int,
    retryable_exceptions: tuple[type[BaseException], ...],
):
    for attempt in Retrying(
        stop=stop_after_attempt(retry_attempts),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(retryable_exceptions),
        reraise=True,
    ):
        with attempt:
            return fn()

    raise RuntimeError("Retry loop exhausted without returning")


def _call_llm(
    client: anthropic.Anthropic,
    system_prompt: str,
    messages: list[dict[str, str]],
    retry_attempts: int,
) -> str:
    response = _call_with_retries(
        lambda: client.messages.create(
            model=MODEL_NAME,
            max_tokens=4096,
            system=system_prompt,
            messages=messages,
        ),
        retry_attempts,
        LLM_RETRYABLE_EXCEPTIONS,
    )

    text_blocks = [block.text for block in response.content if getattr(block, "text", None)]
    if not text_blocks:
        raise ValueError("LLM response did not contain any text content")

    return "\n".join(text_blocks)


def _parse_generated_function(raw_text: str) -> tuple[str, str]:
    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw_text, re.DOTALL)
    json_payload = match.group(1) if match else raw_text

    try:
        parsed = json.loads(json_payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM response was not valid JSON: {exc}") from exc

    function_name = parsed.get("function_name")
    function_code = parsed.get("function_code")

    if not isinstance(function_name, str) or not function_name.strip():
        raise ValueError("LLM response is missing a valid 'function_name'")
    if not isinstance(function_code, str) or not function_code.strip():
        raise ValueError("LLM response is missing a valid 'function_code'")

    try:
        tree = ast.parse(function_code)
    except SyntaxError as exc:
        raise ValueError(f"Generated function code failed to parse: {exc}") from exc

    func_names = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    if function_name not in func_names:
        raise ValueError(
            f"Function '{function_name}' not found in generated code. Found: {func_names}"
        )

    return function_name, function_code


def _post_json_with_retries(
    url: str, payload: dict[str, Any], retry_attempts: int
) -> httpx.Response:
    return _call_with_retries(
        lambda: httpx.post(url, json=payload, timeout=REQUEST_TIMEOUT_SECONDS),
        retry_attempts,
        (httpx.RequestError,),
    )


def _parse_response_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except json.JSONDecodeError:
        return {"detail": response.text}

    if isinstance(body, dict):
        return body

    return {"detail": body}


def _run_verification_test(
    url: str,
    function_code: str,
    function_name: str,
    retry_attempts: int,
) -> dict[str, Any]:
    response = _post_json_with_retries(
        url,
        {
            "function_code": function_code,
            "function_name": function_name,
            "final_answer": "",
        },
        retry_attempts,
    )
    return {
        "url": url,
        "status_code": response.status_code,
        "body": _parse_response_body(response),
    }


def _print_test_result(label: str, result: dict[str, Any]) -> None:
    print(f"{label} status: {result['status_code']}")
    print(json.dumps(result["body"], indent=2))


def _did_converge(
    initial_result: dict[str, Any], completed_result: dict[str, Any]
) -> bool:
    return (
        initial_result["status_code"] == 200
        and initial_result["body"].get("score") == 0.0
        and completed_result["status_code"] == 200
        and completed_result["body"].get("score") == 1.0
    )


def _metadata_list(body: dict[str, Any], key: str) -> list[str]:
    metadata = body.get("metadata", {})
    if not isinstance(metadata, dict):
        return []

    values = metadata.get(key, [])
    if not isinstance(values, list):
        return []

    return [str(value) for value in values]


def _stringify_feedback_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2)


def _trim_feedback_text(text: str) -> str:
    if len(text) <= MAX_FEEDBACK_TEXT_CHARS:
        return text
    return text[:MAX_FEEDBACK_TEXT_CHARS] + "\n... [truncated]"


def _get_initial_failure_feedback(result: dict[str, Any]) -> list[str]:
    if result["status_code"] != 200:
        detail = _stringify_feedback_value(result["body"].get("detail", result["body"]))
        return [
            f"Initial-state test returned HTTP {result['status_code']}.",
            f"Detail: {detail}",
        ]

    score = result["body"].get("score")
    if score == 0.0:
        return []

    unexpected_passes = _metadata_list(result["body"], "passed_checks")
    feedback = [f"Initial-state test expected score 0.0 but got {score}."]
    if unexpected_passes:
        feedback.append("Unexpected passed checks on the initial state:")
        feedback.extend(unexpected_passes)
    else:
        feedback.append(
            "No unexpected passed checks were reported, but the initial-state score was still incorrect."
        )
    return feedback


def _get_completed_failure_feedback(result: dict[str, Any]) -> list[str]:
    if result["status_code"] != 200:
        detail = _stringify_feedback_value(result["body"].get("detail", result["body"]))
        return [
            f"Completed-state test returned HTTP {result['status_code']}.",
            f"Detail: {detail}",
        ]

    score = result["body"].get("score")
    if score == 1.0:
        return []

    failed_checks = _metadata_list(result["body"], "failed_checks")
    feedback = [f"Completed-state test expected score 1.0 but got {score}."]
    if failed_checks:
        feedback.append("Failed checks on the completed state:")
        feedback.extend(failed_checks)
    else:
        feedback.append(
            "No failed checks were reported, but the completed-state score was still incorrect."
        )
    return feedback


def _build_attempt_feedback(
    attempt_number: int,
    function_name: str | None,
    function_code: str | None,
    raw_text: str | None,
    generation_error: str | None = None,
    initial_result: dict[str, Any] | None = None,
    completed_result: dict[str, Any] | None = None,
) -> str:
    lines = [f"## Previous Attempt {attempt_number}"]

    if function_name:
        lines.append(f"Function name: `{function_name}`")

    if function_code:
        lines.extend(
            [
                "Generated function code:",
                "```python",
                function_code,
                "```",
            ]
        )
    elif raw_text:
        lines.extend(
            [
                "Raw LLM response from the previous attempt:",
                "```text",
                _trim_feedback_text(raw_text),
                "```",
            ]
        )

    if generation_error:
        lines.extend(
            [
                "Generation issue:",
                f"- {generation_error}",
            ]
        )

    initial_feedback = _get_initial_failure_feedback(initial_result) if initial_result else []
    if initial_feedback:
        lines.append("Initial-state feedback:")
        lines.extend(f"- {item}" for item in initial_feedback)

    completed_feedback = (
        _get_completed_failure_feedback(completed_result) if completed_result else []
    )
    if completed_feedback:
        lines.append("Completed-state feedback:")
        lines.extend(f"- {item}" for item in completed_feedback)

    lines.append(
        "Write a corrected replacement function that fixes the issues above. Return only the JSON object in the required format."
    )

    return "\n".join(lines)


def run_pipeline(
    task: str,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    call_retry_attempts: int = DEFAULT_CALL_RETRY_ATTEMPTS,
):
    if max_iterations < 1:
        raise ValueError("max_iterations must be at least 1")
    if call_retry_attempts < 1:
        raise ValueError("call_retry_attempts must be at least 1")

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
    system_prompt = _build_system_prompt(
        task, task_config["name"], helpers_code, example_fn
    )
    messages = [
        {
            "role": "user",
            "content": _build_user_prompt(request_spec, task_config["additional_context"]),
        }
    ]

    run_test_endpoint = _build_test_runner_url(
        test_runner_base_url, task_config["run_test_route"]
    )
    run_test_completed_endpoint = _build_test_runner_url(
        test_runner_base_url, task_config["run_test_completed_route"]
    )

    for attempt_number in range(1, max_iterations + 1):
        print(f"\n=== Attempt {attempt_number}/{max_iterations} ===")

        raw_text: str | None = None
        function_name: str | None = None
        function_code: str | None = None

        try:
            print("Calling LLM...")
            raw_text = _call_llm(client, system_prompt, messages, call_retry_attempts)
            print(f"LLM response length: {len(raw_text)} chars")
            function_name, function_code = _parse_generated_function(raw_text)
            print(f"Generated function: {function_name}")
        except anthropic.AnthropicError as exc:
            print(
                f"Error: LLM call failed after {call_retry_attempts} attempts: {exc}"
            )
            sys.exit(1)
        except ValueError as exc:
            print(f"Generation failed on attempt {attempt_number}: {exc}")
            messages[0]["content"] += "\n\n" + _build_attempt_feedback(
                attempt_number=attempt_number,
                function_name=function_name,
                function_code=function_code,
                raw_text=raw_text,
                generation_error=str(exc),
            )
            continue

        try:
            print(f"Calling {run_test_endpoint}...")
            initial_result = _run_verification_test(
                run_test_endpoint,
                function_code,
                function_name,
                call_retry_attempts,
            )
            _print_test_result("Initial test", initial_result)

            print(f"\nCalling {run_test_completed_endpoint}...")
            completed_result = _run_verification_test(
                run_test_completed_endpoint,
                function_code,
                function_name,
                call_retry_attempts,
            )
            _print_test_result("Completed test", completed_result)
        except httpx.RequestError as exc:
            print(
                "Error: Could not connect to the test runner after "
                f"{call_retry_attempts} attempts: {exc}"
            )
            sys.exit(1)

        if _did_converge(initial_result, completed_result):
            print("\nSUCCESS!")
            os.makedirs("output", exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            outpath = f"output/{function_name}_{timestamp}.py"
            with open(outpath, "w", encoding="utf-8") as f:
                f.write(function_code)
            print(f"Wrote {outpath}")
            return

        messages[0]["content"] += "\n\n" + _build_attempt_feedback(
            attempt_number=attempt_number,
            function_name=function_name,
            function_code=function_code,
            raw_text=raw_text,
            initial_result=initial_result,
            completed_result=completed_result,
        )
        print(
            "\nAttempt did not converge; appended failed-test feedback to the user prompt "
            "for the next iteration."
        )

    print(
        f"\nFAILED: Reached max_iterations={max_iterations} without producing a converged verification function."
    )


if __name__ == "__main__":
    run_pipeline(sys.argv[1] if len(sys.argv) > 1 else "wiki")
