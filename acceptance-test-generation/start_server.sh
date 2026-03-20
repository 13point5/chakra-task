#!/usr/bin/env bash
set -euo pipefail

echo "Starting verify-code mock server on port 8083..."
uvicorn server:app --host 0.0.0.0 --port 8083
