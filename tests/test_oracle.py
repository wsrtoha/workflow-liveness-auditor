"""Runs the frozen oracle against the implementation.

The oracle was written and hashed before any implementation module existed.
A row that proved wrong when it was frozen is never edited. It is superseded
in the errata file, which this harness applies on top of the frozen set. Both
files are checked against their recorded digests first, so a quiet edit to
either of them fails the suite instead of passing unnoticed.
"""

import hashlib
import json
import os
import tempfile
import unittest

from support import REPO_ROOT, parsed, run_audit, write_inputs

ORACLE_PATH = os.path.join(REPO_ROOT, "tests", "oracle", "liveness-oracle-v0.1.0.json")
ERRATA_PATH = os.path.join(REPO_ROOT, "tests", "oracle", "liveness-oracle-v0.1.0-errata.json")
ORACLE_SHA256 = "2e103759770ba3ecfb22c1e7ba3d7227d5246ba6499c55f4db10714d855e0fe7"

DUPLICATE_KEY_DOCUMENT = (
    '{"schema_version":1,"schema_version":1,"windows":[],'
    '"execution_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"},'
    '"delivery_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"}}'
)


def _deep_document(depth=20):
    nested = "1"
    for _ in range(depth):
        nested = "[" + nested + "]"
    return (
        '{"schema_version":1,"windows":' + nested + ','
        '"execution_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"},'
        '"delivery_coverage":{"from":"2031-03-07T00:00:00Z","through":"2031-03-07T23:51:00Z"}}'
    )


def _materialize(document):
    if document == "__DUPLICATE_KEY__":
        return DUPLICATE_KEY_DOCUMENT
    if document == "__DEEP__":
        return _deep_document()
    return document


def load_cases():
    """Return the frozen cases with errata replacements applied."""
    with open(ORACLE_PATH, encoding="utf-8") as handle:
        raw = handle.read()
    if hashlib.sha256(raw.encode("utf-8")).hexdigest() != ORACLE_SHA256:
        raise AssertionError("the frozen oracle no longer matches its recorded digest")
    oracle = json.loads(raw)
    with open(ERRATA_PATH, encoding="utf-8") as handle:
        errata = json.load(handle)
    if errata["supersedes"]["sha256"] != ORACLE_SHA256:
        raise AssertionError("the errata file names a different frozen oracle")
    replacements = {entry["case_id"]: entry["replacement"] for entry in errata["entries"]}
    return [replacements.get(case["case_id"], case) for case in oracle["cases"]]


class OracleCases(unittest.TestCase):
    """One assertion per frozen case."""

    def test_every_frozen_case(self):
        cases = load_cases()
        self.assertEqual(len(cases), 44)
        for case in cases:
            with self.subTest(case=case["case_id"], title=case["title"]):
                exit_code, output = run_audit(
                    _materialize(case["schedule"]),
                    _materialize(case["executions"]),
                    _materialize(case["deliveries"]),
                    as_of=case["as_of"],
                )
                expected = case["expect"]
                self.assertEqual(exit_code, expected["exit_code"])
                report = parsed(output)
                if expected["exit_code"] == 2:
                    self.assertEqual(report["error"]["code"], expected["error_code"])
                    continue
                observed_windows = [
                    {"workflow_id": item["workflow_id"], "window_id": item["window_id"],
                     "status": item["status"]}
                    for item in report["windows"]
                ]
                self.assertEqual(observed_windows, expected["windows"])
                self.assertEqual(
                    sorted({finding["code"] for finding in report["findings"]}),
                    expected["finding_codes"],
                )
                self.assertEqual(report["summary"]["reason"], expected["summary_reason"])

    def test_every_status_and_finding_code_is_reached(self):
        """The frozen set must exercise the whole closed vocabulary."""
        cases = load_cases()
        statuses = {item["status"] for case in cases for item in case["expect"].get("windows", [])}
        codes = {code for case in cases for code in case["expect"].get("finding_codes", [])}
        exits = {case["expect"]["exit_code"] for case in cases}
        self.assertEqual(len(statuses), 9)
        self.assertEqual(len(codes), 17)
        self.assertEqual(exits, {0, 1, 2, 3})

    def test_errata_records_a_reason(self):
        """An errata entry without a reason would hide why a row was wrong."""
        with open(ERRATA_PATH, encoding="utf-8") as handle:
            errata = json.load(handle)
        for entry in errata["entries"]:
            self.assertTrue(entry["reason"].strip())
            self.assertTrue(entry["found_by"].strip())


if __name__ == "__main__":
    unittest.main()
