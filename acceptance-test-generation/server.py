"""Mock test runner server for the template verification interview question.

Executes candidate-submitted verification functions against app state snapshots
and returns structured pass/fail results.
"""

import json
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

SEED_DATA_PATH = Path(__file__).parent / "wiki" / "seed_data.json"
SEED_DATA_COMPLETED_PATH = Path(__file__).parent / "wiki" / "seed_data_completed.json"
HELPERS_PATH = Path(__file__).parent / "wiki" / "helpers.py"

SEED_DATA_TRACKER_PATH = Path(__file__).parent / "tracker" / "seed_data.json"
SEED_DATA_COMPLETED_TRACKER_PATH = Path(__file__).parent / "tracker" / "seed_data_completed.json"
HELPERS_TRACKER_PATH = Path(__file__).parent / "tracker" / "helpers.py"

SEED_DATA_EMAIL_PATH = Path(__file__).parent / "email" / "seed_data.json"
SEED_DATA_EMAIL_DRAFTED_PATH = Path(__file__).parent / "email" / "seed_data_drafted.json"
SEED_DATA_EMAIL_SENT_PATH = Path(__file__).parent / "email" / "seed_data_sent.json"
HELPERS_EMAIL_PATH = Path(__file__).parent / "email" / "helpers.py"

# Prepended to every submitted function before execution
CODE_PREAMBLE = """\
# -*- coding: utf-8 -*-
from typing import List, Dict, Any, Optional, Tuple, Literal, TypedDict as _TypedDict

# Test result type definitions
class TestMetadata(_TypedDict):
    passed_checks: list[str]
    failed_checks: list[str]

class TestResult(_TypedDict):
    score: Literal[1.0, 0.0]
    metadata: TestMetadata

"""


# ---------------------------------------------------------------------------
# Mock backend — provides database access to test functions
# ---------------------------------------------------------------------------

class MockBackend:
    """In-memory backend backed by a JSON data file."""

    def __init__(self, data: dict[str, Any]):
        self._data = data

    def query(self, query: dict[str, Any]) -> list[dict[str, Any]]:
        collection = query.get("collection", "")
        filt = query.get("filter", {})

        docs = self._data.get(collection, [])
        if not filt:
            return docs

        # Exact-match filtering on all filter key/value pairs
        result = []
        for doc in docs:
            if all(doc.get(k) == v for k, v in filt.items()):
                result.append(doc)
        return result


class MockDatabaseClient:
    """Provides .backend(service_name) to access app data."""

    def __init__(self, data: dict[str, Any]):
        self._backend = MockBackend(data)

    def backend(self, service_name: str) -> MockBackend:
        return self._backend


# ---------------------------------------------------------------------------
# Load data once at startup
# ---------------------------------------------------------------------------

_seed_data: dict[str, Any] = {}
_seed_data_completed: dict[str, Any] = {}
_helpers_code: str = ""

_seed_data_tracker: dict[str, Any] = {}
_seed_data_completed_tracker: dict[str, Any] = {}
_helpers_tracker_code: str = ""

_seed_data_email: dict[str, Any] = {}
_seed_data_email_drafted: dict[str, Any] = {}
_seed_data_email_sent: dict[str, Any] = {}
_helpers_email_code: str = ""


@asynccontextmanager
async def lifespan(app):
    global _seed_data, _seed_data_completed, _helpers_code
    global _seed_data_tracker, _seed_data_completed_tracker, _helpers_tracker_code
    global _seed_data_email, _seed_data_email_drafted, _seed_data_email_sent, _helpers_email_code
    _seed_data = json.loads(SEED_DATA_PATH.read_text())
    _seed_data_completed = json.loads(SEED_DATA_COMPLETED_PATH.read_text())
    _helpers_code = HELPERS_PATH.read_text()
    _seed_data_tracker = json.loads(SEED_DATA_TRACKER_PATH.read_text())
    _seed_data_completed_tracker = json.loads(SEED_DATA_COMPLETED_TRACKER_PATH.read_text())
    _helpers_tracker_code = HELPERS_TRACKER_PATH.read_text()
    _seed_data_email = json.loads(SEED_DATA_EMAIL_PATH.read_text())
    _seed_data_email_drafted = json.loads(SEED_DATA_EMAIL_DRAFTED_PATH.read_text())
    _seed_data_email_sent = json.loads(SEED_DATA_EMAIL_SENT_PATH.read_text())
    _helpers_email_code = HELPERS_EMAIL_PATH.read_text()
    yield


app = FastAPI(title="Mock Test Runner Server", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class RunTestRequest(BaseModel):
    function_code: str
    function_name: str
    final_answer: str = ""


class RunTestResponse(BaseModel):
    score: float
    metadata: dict[str, Any]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


def _run_test(req: RunTestRequest, data: dict[str, Any], helpers_code: str | None = None) -> RunTestResponse:
    """Shared logic for test runner endpoints."""
    # 1. Build the full code: preamble + helpers + submitted function
    effective_helpers = helpers_code if helpers_code is not None else _helpers_code
    full_code = CODE_PREAMBLE + effective_helpers + "\n\n" + req.function_code

    # 2. Compile and exec
    namespace: dict[str, Any] = {}
    try:
        exec(full_code, namespace)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Code failed to compile/exec:\n{traceback.format_exc()}")

    # 3. Look up the function
    fn = namespace.get(req.function_name)
    if fn is None or not callable(fn):
        available = [k for k, v in namespace.items() if callable(v) and not k.startswith("_")]
        raise HTTPException(
            status_code=400,
            detail=f"Function '{req.function_name}' not found. Available callables: {available}",
        )

    # 4. Call the function with (db, final_answer)
    db = MockDatabaseClient(data)
    try:
        result = fn(db, req.final_answer)
    except Exception:
        raise HTTPException(status_code=500, detail=f"Function crashed at runtime:\n{traceback.format_exc()}")

    # 5. Return score + metadata
    score = result.get("score", 0.0) if isinstance(result, dict) else 0.0
    metadata = result.get("metadata", {}) if isinstance(result, dict) else {}
    return RunTestResponse(score=score, metadata=metadata)


@app.post("/run-test", response_model=RunTestResponse)
def run_test(req: RunTestRequest):
    """Run verification function against INITIAL state (template not yet applied). Expect score 0.0."""
    return _run_test(req, _seed_data)


@app.post("/run-test-completed", response_model=RunTestResponse)
def run_test_completed(req: RunTestRequest):
    """Run verification function against COMPLETED state (template applied). Expect score 1.0."""
    return _run_test(req, _seed_data_completed)


@app.post("/run-test-tracker", response_model=RunTestResponse)
def run_test_tracker(req: RunTestRequest):
    """Run verification function against INITIAL tracker state. Expect score 0.0."""
    return _run_test(req, _seed_data_tracker, helpers_code=_helpers_tracker_code)


@app.post("/run-test-completed-tracker", response_model=RunTestResponse)
def run_test_completed_tracker(req: RunTestRequest):
    """Run verification function against COMPLETED tracker state. Expect score 1.0."""
    return _run_test(req, _seed_data_completed_tracker, helpers_code=_helpers_tracker_code)


@app.post("/run-test-email", response_model=RunTestResponse)
def run_test_email(req: RunTestRequest):
    """Run verification function against INITIAL email state. Expect score 0.0."""
    return _run_test(req, _seed_data_email, helpers_code=_helpers_email_code)


@app.post("/run-test-email-drafted", response_model=RunTestResponse)
def run_test_email_drafted(req: RunTestRequest):
    """Run verification function against DRAFTED email state (intermediate)."""
    return _run_test(req, _seed_data_email_drafted, helpers_code=_helpers_email_code)


@app.post("/run-test-email-sent", response_model=RunTestResponse)
def run_test_email_sent(req: RunTestRequest):
    """Run verification function against SENT email state. Expect score 1.0."""
    return _run_test(req, _seed_data_email_sent, helpers_code=_helpers_email_code)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8083)
