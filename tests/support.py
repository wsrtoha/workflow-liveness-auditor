"""Shared helpers for the test suite.

Every test builds its own input files in a temporary directory and runs the
command as a separate process, so the tests exercise the real entry point
rather than a function called from inside the test runner.
"""

import json
import os
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WORKFLOW = "wf-alpha"
WINDOW = "w-0001"
START = "2031-03-07T04:17:00Z"
END = "2031-03-07T05:43:00Z"
DEADLINE = "2031-03-07T06:13:00Z"
AS_OF = "2031-03-07T23:51:00Z"
COVERAGE_FROM = "2031-03-07T00:00:00Z"


def window(**overrides):
    base = {
        "workflow_id": WORKFLOW, "window_id": WINDOW, "start": START, "end": END,
        "delivery_grace_s": 1800, "max_latency_s": 900, "max_evidence_age_s": 604800,
    }
    base.update(overrides)
    return base


def schedule(windows=None, through=AS_OF, **overrides):
    base = {
        "schema_version": 1,
        "windows": [window()] if windows is None else windows,
        "execution_coverage": {"from": COVERAGE_FROM, "through": through},
        "delivery_coverage": {"from": COVERAGE_FROM, "through": through},
    }
    base.update(overrides)
    return base


def execution(**overrides):
    base = {
        "execution_id": "ex-0001", "workflow_id": WORKFLOW, "window_id": WINDOW,
        "started_at": "2031-03-07T04:31:00Z", "ended_at": "2031-03-07T04:52:00Z",
        "status": "SUCCESS", "observed_at": "2031-03-07T04:53:00Z",
    }
    base.update(overrides)
    return base


def delivery(**overrides):
    base = {
        "delivery_id": "dl-0001", "execution_id": "ex-0001", "workflow_id": WORKFLOW,
        "window_id": WINDOW, "delivered_at": "2031-03-07T05:01:00Z",
        "observed_at": "2031-03-07T05:02:00Z",
    }
    base.update(overrides)
    return base


def stream(records=()):
    return {"schema_version": 1, "records": list(records)}


def write_inputs(directory, sched, executions, deliveries):
    """Write the three documents and return their paths."""
    paths = []
    for name, document in (("schedule", sched), ("executions", executions), ("deliveries", deliveries)):
        path = os.path.join(directory, name + ".json")
        if isinstance(document, str):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(document)
        elif isinstance(document, bytes):
            with open(path, "wb") as handle:
                handle.write(document)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(document))
        paths.append(path)
    return paths


def run_audit(sched, executions, deliveries, as_of=AS_OF, report_format=None, cwd=None):
    """Run one audit and return the exit code with the parsed or raw output."""
    with tempfile.TemporaryDirectory() as directory:
        schedule_path, execution_path, delivery_path = write_inputs(
            directory, sched, executions, deliveries
        )
        command = [
            sys.executable, "-m", "liveness_lab", "audit",
            "--schedule", schedule_path, "--executions", execution_path,
            "--deliveries", delivery_path, "--as-of", as_of,
        ]
        if report_format is not None:
            command += ["--format", report_format]
        finished = subprocess.run(
            command, capture_output=True, text=True, cwd=cwd or REPO_ROOT
        )
    return finished.returncode, finished.stdout


def run_audit_paths(schedule_path, execution_path, delivery_path, as_of=AS_OF):
    """Run one audit over paths the caller already prepared."""
    finished = subprocess.run(
        [sys.executable, "-m", "liveness_lab", "audit",
         "--schedule", schedule_path, "--executions", execution_path,
         "--deliveries", delivery_path, "--as-of", as_of],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    return finished.returncode, finished.stdout


def parsed(output):
    return json.loads(output)


def codes(report):
    return sorted({finding["code"] for finding in report["findings"]})


def statuses(report):
    return [item["status"] for item in report["windows"]]
