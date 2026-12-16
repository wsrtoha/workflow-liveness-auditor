"""Regression cases for the findings of the two reviews by a second AI provider.

The cases come from that provider's probes. Both case files are checked
against their recorded digests before any case runs. Each case is checked
against the whole report: the complete finding list, the null keys of findings
about unknown windows, the explicit counts, the coverage blocks, the Markdown
rendering and the byte-identical output under reversed input order, where asked.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from support import REPO_ROOT, write_inputs

REGRESSION_FILES = (
    ("regressions-v0.1.1.json", "bfd10c64efafd9542d4fded08724fb3904d96a09920e09cae2e75584e5c9f10e"),
    ("regressions-v0.1.2.json", "ea5c8754760c52e959aaddf46579e2d31027cf947e2afbc5b39fd9a5200bc9cb"),
)


def _escaped_schedule(escape):
    return (
        '{"schema_version":1,"windows":[{"workflow_id":"wf-alpha","window_id":"w-' + escape + '",'
        '"start":"2031-03-07T04:17:00Z","end":"2031-03-07T05:43:00Z","delivery_grace_s":1800,'
        '"max_latency_s":900,"max_evidence_age_s":604800}],'
        '"execution_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"},'
        '"delivery_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"}}'
    )


SENTINELS = {
    "__ESCAPED_SURROGATE__": _escaped_schedule("\\ud800"),
    "__ESCAPED_CONTROL__": _escaped_schedule("\\u0007"),
}


def _reverse(document):
    if isinstance(document, dict) and isinstance(document.get("records"), list):
        return dict(document, records=list(reversed(document["records"])))
    if isinstance(document, dict) and isinstance(document.get("windows"), list):
        return dict(document, windows=list(reversed(document["windows"])))
    return document


def _run(case, report_format="json", reverse=False):
    documents = [SENTINELS[case[name]] if isinstance(case[name], str) else case[name] for name in ("schedule", "executions", "deliveries")]
    if reverse:
        documents = [_reverse(document) for document in documents]
    with tempfile.TemporaryDirectory() as directory:
        paths = write_inputs(directory, *documents)
        finished = subprocess.run(
            [sys.executable, "-m", "liveness_lab", "audit", "--schedule", paths[0],
             "--executions", paths[1], "--deliveries", paths[2],
             "--as-of", case["as_of"], "--format", report_format],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
    return finished.returncode, finished.stdout


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def load_cases():
    cases = []
    for name, digest in REGRESSION_FILES:
        with open(os.path.join(REPO_ROOT, "tests", "oracle", name), encoding="utf-8") as handle:
            raw = handle.read()
        if hashlib.sha256(raw.encode("utf-8")).hexdigest() != digest:
            raise AssertionError(f"{name} no longer matches its recorded digest")
        cases += json.loads(raw)["cases"]
    return cases


class RegressionCases(unittest.TestCase):

    def test_every_regression_case(self):
        cases = load_cases()
        self.assertEqual(len(cases), 23)
        for case in cases:
            with self.subTest(case=case["case_id"], title=case["title"]):
                self._check(case)

    def _check(self, case):
        expect = case["expect"]
        exit_code, output = _run(case)
        self.assertEqual(exit_code, expect["exit_code"])
        report = json.loads(output)
        if expect["exit_code"] == 2:
            self.assertEqual(report["error"]["code"], expect["error_code"])
            return
        statuses = {window["window_id"]: window["status"] for window in report["windows"]}
        self.assertEqual(statuses, expect["statuses"])
        self.assertEqual(sorted({f["code"] for f in report["findings"]}), expect["finding_codes"])
        if "summary_reason" in expect:
            self.assertEqual(report["summary"]["reason"], expect["summary_reason"])
        if "findings_exact" in expect:
            self.assertEqual(
                sorted(_canonical(f) for f in report["findings"]),
                sorted(_canonical(f) for f in expect["findings_exact"]),
            )
        if expect.get("unique_findings"):
            encoded = [_canonical(f) for f in report["findings"]]
            self.assertEqual(len(encoded), len(set(encoded)))
        if expect.get("report_coverage_present"):
            self.assertIn("coverage", report)
        for stream, fields in expect.get("report_coverage", {}).items():
            for key, value in fields.items():
                self.assertEqual(report["coverage"][stream][key], value, (stream, key))
        for key, value in expect.get("summary_fields", {}).items():
            self.assertEqual(report["summary"][key], value, key)
        for window_id, streams in expect.get("window_coverage", {}).items():
            window = next(w for w in report["windows"] if w["window_id"] == window_id)
            for stream, fields in streams.items():
                for key, value in fields.items():
                    self.assertEqual(window["coverage"][stream][key], value, (window_id, stream, key))
        for window_id, fields in expect.get("window_fields", {}).items():
            window = next(w for w in report["windows"] if w["window_id"] == window_id)
            for key, value in fields.items():
                self.assertEqual(window[key], value, (window_id, key))
        if expect.get("permutation_invariant"):
            _code, reversed_output = _run(case, reverse=True)
            self.assertEqual(reversed_output, output)
        if expect.get("markdown_parity"):
            markdown_code, markdown = _run(case, report_format="markdown")
            self.assertEqual(markdown_code, exit_code)
            for finding in report["findings"]:
                for key, value in finding.items():
                    if key in ("code", "workflow_id", "window_id", "record_kind", "record_id", "count"):
                        continue
                    self.assertIn(f"{key}={value}", markdown, finding)
                self.assertIn(f"| {finding['count']} |", markdown, finding)
            for window in report["windows"]:
                for stream in ("execution", "delivery"):
                    block = window["coverage"][stream]
                    self.assertIn(f"{block['covered_s']}/{block['required_s']}", markdown)
            for key, value in report["summary"].items():
                if isinstance(value, int) and not isinstance(value, bool):
                    self.assertIn(str(value), markdown, key)


if __name__ == "__main__":
    unittest.main()
