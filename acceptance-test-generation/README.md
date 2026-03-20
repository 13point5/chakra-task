# Automated Acceptance Test Generation

## Problem

You have a working pipeline (`pipeline.py`) that uses an LLM to generate Python **verification functions** for a wiki application. Your task is to **refactor it** to also support a second app type: a **project tracker**.

## Background

We build applications with **AI assistants** — users describe what they want in natural language, and the AI configures their workspace automatically. Before shipping, we run a QA test suite: realistic user requests paired with verification functions that check whether the AI fulfilled each request correctly.

Writing verifiers by hand doesn't scale, so we use an LLM to generate them. A verification function inspects the app's database state and returns:
- **Score 0.0** — the AI assistant has NOT fulfilled the request
- **Score 1.0** — the AI assistant fulfilled the request correctly

## Setup

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (Python package manager)

### Steps

1. Install dependencies:
   ```bash
   uv sync
   ```

2. Start the test runner server (in a separate terminal):
   ```bash
   uv run python server.py
   ```

3. Verify the server is running:
   ```bash
   curl http://localhost:8083/health
   # → {"status": "ok"}
   ```

4. Set your API key:
   ```bash
   export ANTHROPIC_API_KEY=sk-ant-...
   ```

## What you have

`pipeline.py` is a working pipeline that generates verification functions for the **wiki** app type. Run it to see it work:

```bash
uv run python pipeline.py
```

The server already supports both wiki and tracker endpoints — no server changes needed.

## Your task

1. Refactor `pipeline.py` to support both **wiki** and **tracker** app types. The pipeline should be parameterized so adding a new app type requires minimal changes.
2. The current pipeline makes a single attempt — if the LLM generates a bad function, it just prints the scores and exits. Add a **feedback loop** that uses the API response to tell the LLM what went wrong and retries until the function converges (score 0.0 on initial, 1.0 on completed).

## Files provided

| File | Description |
|------|-------------|
| `pipeline.py` | The working wiki-only pipeline — **start here** |
| `wiki/request_spec.json` | Wiki user request and expected outcome |
| `wiki/seed_data.json` | Wiki state before the AI runs |
| `wiki/seed_data_completed.json` | Wiki state after the AI fulfills the request |
| `wiki/helpers.py` | Wiki helper functions available to verification functions |
| `wiki/example_test.py` | Wiki example verification function |
| `tracker/request_spec.json` | Tracker user request and expected outcome |
| `tracker/seed_data.json` | Tracker state before the AI runs |
| `tracker/seed_data_completed.json` | Tracker state after the AI fulfills the request |
| `tracker/helpers.py` | Tracker helper functions |
| `tracker/example_test.py` | Tracker example verification function |
| `server.py` | The test runner server (already running) |

## API

**Wiki endpoints:**

| Endpoint | Runs against | Expected score |
|----------|-------------|----------------|
| `POST /run-test` | Initial wiki state | **0.0** |
| `POST /run-test-completed` | Completed wiki state | **1.0** |

**Tracker endpoints:**

| Endpoint | Runs against | Expected score |
|----------|-------------|----------------|
| `POST /run-test-tracker` | Initial tracker state | **0.0** |
| `POST /run-test-completed-tracker` | Completed tracker state | **1.0** |

**Request body (same for all):**
```json
{
  "function_code": "def check_template(db, final_answer):\n    ...",
  "function_name": "check_template",
  "final_answer": ""
}
```

**Response body:**
```json
{
  "score": 0.0,
  "metadata": {
    "passed_checks": ["[PASS] Check that passed", "..."],
    "failed_checks": ["[FAIL] Check that failed", "..."]
  }
}
```

Non-200 responses (400, 500) return an error `detail` string.

## Key details

- The server prepends the app's `helpers.py` and type definitions to your function code before executing it
- Your functions should **use the helpers** and follow the pattern in each app's `example_test.py`
- Do NOT include imports in your function code — they're prepended automatically
- The tracker uses `db.backend("tracker")` instead of `db.backend("wiki")`
