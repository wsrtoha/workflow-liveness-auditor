"""Adversarial cases the frozen oracle cannot express as small literal rows.

These are the inputs a laboratory meets when something is wrong with the file
rather than with the data inside it: a path that is not an ordinary file, a
document built to exhaust a parser, a stream past its record ceiling. Two of
them are regressions for defects the author found while first running the
implementation against the oracle, and each names the defect it guards.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

import hashlib

from support import (
    AS_OF, END, REPO_ROOT, codes, delivery, execution, parsed, run_audit,
    run_audit_paths, schedule, statuses, stream, window, write_inputs,
)


def _digest(path):
    """Return a file digest without leaving the descriptor open."""
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class HostilePaths(unittest.TestCase):
    """An input path that is not an ordinary file is refused, never opened."""

    def _refuse(self, make_path):
        with tempfile.TemporaryDirectory() as directory:
            schedule_path, execution_path, delivery_path = write_inputs(
                directory, schedule(), stream(), stream()
            )
            target = make_path(directory, schedule_path)
            finished = subprocess.run(
                [sys.executable, "-m", "liveness_lab", "audit", "--schedule", target,
                 "--executions", execution_path, "--deliveries", delivery_path,
                 "--as-of", AS_OF],
                capture_output=True, text=True, cwd=REPO_ROOT, timeout=20,
            )
        self.assertEqual(finished.returncode, 2)
        self.assertEqual(json.loads(finished.stdout)["error"]["code"], "INPUT_PATH")

    def test_named_pipe_is_refused_without_blocking(self):
        """Regression for defect D-2, found by the author.

        The first implementation opened the path with O_RDONLY alone. A named
        pipe with no writer blocks inside open itself, so the type check that
        follows never runs and the command hangs instead of refusing. Without
        O_NONBLOCK this test does not fail, it never finishes.
        """
        def make(directory, _schedule_path):
            path = os.path.join(directory, "pipe.json")
            os.mkfifo(path)
            return path
        self._refuse(make)

    def test_symbolic_link_is_refused(self):
        def make(directory, schedule_path):
            path = os.path.join(directory, "link.json")
            os.symlink(schedule_path, path)
            return path
        self._refuse(make)

    def test_character_device_is_refused(self):
        self._refuse(lambda _directory, _schedule: "/dev/zero")

    def test_directory_is_refused(self):
        def make(directory, _schedule_path):
            path = os.path.join(directory, "adir")
            os.mkdir(path)
            return path
        self._refuse(make)

    def test_missing_path_is_refused(self):
        self._refuse(lambda directory, _s: os.path.join(directory, "absent.json"))


class QuarantineKeepsTheConflict(unittest.TestCase):
    """Regression for defect D-1, found by the author.

    One identifier carrying two bodies is quarantined, and the first
    implementation then dropped it from evaluation entirely. The window it had
    claimed was left with no execution at all and read as a clean absence,
    which the decision table forbids: an excluded record may not turn a window
    healthy or missed.
    """

    def test_conflicting_record_does_not_leave_the_window_missed(self):
        executions = stream([
            execution(),
            execution(ended_at="2031-03-07T05:02:00Z", observed_at="2031-03-07T05:03:00Z"),
        ])
        exit_code, output = run_audit(schedule(), executions, stream())
        report = parsed(output)
        self.assertEqual(exit_code, 1)
        self.assertEqual(statuses(report), ["CONFLICT"])
        self.assertIn("CONFLICTING_RECORD", codes(report))
        self.assertNotIn("MISSED_EXECUTION", codes(report))

    def test_conflict_reaches_every_window_the_record_claimed(self):
        windows = [window(), window(window_id="w-0002", start="2031-03-07T06:23:00Z",
                                    end="2031-03-07T07:51:00Z")]
        executions = stream([
            execution(),
            execution(ended_at="2031-03-07T05:02:00Z", observed_at="2031-03-07T05:03:00Z"),
            execution(execution_id="ex-0002", window_id="w-0002",
                      started_at="2031-03-07T06:38:00Z", ended_at="2031-03-07T07:02:00Z",
                      observed_at="2031-03-07T07:03:00Z"),
            execution(execution_id="ex-0002", window_id="w-0002",
                      started_at="2031-03-07T06:38:00Z", ended_at="2031-03-07T07:09:00Z",
                      observed_at="2031-03-07T07:10:00Z"),
        ])
        _exit_code, output = run_audit(schedule(windows=windows), executions, stream())
        self.assertEqual(statuses(parsed(output)), ["CONFLICT", "CONFLICT"])


class Bounds(unittest.TestCase):
    """Every ceiling refuses rather than truncating."""

    def test_record_ceiling(self):
        records = [execution(execution_id=f"ex-{index:05d}") for index in range(10_001)]
        exit_code, output = run_audit(schedule(), stream(records), stream())
        self.assertEqual(exit_code, 2)
        self.assertEqual(parsed(output)["error"]["code"], "INPUT_LIMIT")

    def test_window_ceiling(self):
        windows = []
        for index in range(1_001):
            offset = index * 120
            windows.append(window(
                window_id=f"w-{index:05d}",
                start=f"2031-03-07T00:00:{0:02d}Z".replace("00:00:00", "00:00:00"),
            ))
        # Distinct non-overlapping windows are not needed to reach the ceiling,
        # which is checked before any window is parsed.
        exit_code, output = run_audit(schedule(windows=windows), stream(), stream())
        self.assertEqual(exit_code, 2)
        self.assertEqual(parsed(output)["error"]["code"], "INPUT_LIMIT")

    def test_file_size_ceiling(self):
        padding = "x" * (2 * 1024 * 1024 + 16)
        document = '{"schema_version":1,"windows":[],"note":"' + padding + '"}'
        exit_code, output = run_audit(document, stream(), stream())
        self.assertEqual(exit_code, 2)
        self.assertEqual(parsed(output)["error"]["code"], "INPUT_LIMIT")

    def test_byte_order_mark(self):
        document = ("﻿" + json.dumps(schedule())).encode("utf-8")
        exit_code, output = run_audit(document, stream(), stream())
        self.assertEqual(exit_code, 2)
        self.assertEqual(parsed(output)["error"]["code"], "INPUT_ENCODING")

    def test_invalid_utf8(self):
        exit_code, output = run_audit(b'{"schema_version":1,\xff}', stream(), stream())
        self.assertEqual(exit_code, 2)
        self.assertEqual(parsed(output)["error"]["code"], "INPUT_ENCODING")


class Arguments(unittest.TestCase):
    """The command line is closed too."""

    def _run(self, *extra):
        with tempfile.TemporaryDirectory() as directory:
            paths = write_inputs(directory, schedule(), stream(), stream())
            command = [sys.executable, "-m", "liveness_lab", "audit",
                       "--schedule", paths[0], "--executions", paths[1],
                       "--deliveries", paths[2], "--as-of", AS_OF, *extra]
            return subprocess.run(command, capture_output=True, text=True, cwd=REPO_ROOT)

    def test_unknown_argument(self):
        finished = self._run("--verbose")
        self.assertEqual(finished.returncode, 2)
        self.assertEqual(json.loads(finished.stdout)["error"]["code"], "INPUT_SCHEMA")

    def test_repeated_argument(self):
        finished = self._run("--schedule", "/dev/null")
        self.assertEqual(finished.returncode, 2)

    def test_repeated_format_is_refused(self):
        """The contract says no argument repeats, and that includes the optional one."""
        finished = self._run("--format", "json", "--format", "markdown")
        self.assertEqual(finished.returncode, 2)
        self.assertEqual(json.loads(finished.stdout)["error"]["code"], "INPUT_SCHEMA")

    def test_unknown_format(self):
        finished = self._run("--format", "yaml")
        self.assertEqual(finished.returncode, 2)

    def test_missing_argument(self):
        finished = subprocess.run(
            [sys.executable, "-m", "liveness_lab", "audit", "--as-of", AS_OF],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        self.assertEqual(finished.returncode, 2)


class Determinism(unittest.TestCase):
    """Order, directory and the actual time of day change nothing."""

    def test_permuted_arrays_give_identical_bytes(self):
        windows = [window(), window(window_id="w-0002", start="2031-03-07T06:23:00Z",
                                    end="2031-03-07T07:51:00Z")]
        records = [
            execution(),
            execution(execution_id="ex-0002", window_id="w-0002",
                      started_at="2031-03-07T06:38:00Z", ended_at="2031-03-07T07:02:00Z",
                      status="FAILED", observed_at="2031-03-07T07:03:00Z"),
        ]
        outputs = set()
        for order in ((0, 1), (1, 0)):
            sched = schedule(windows=[windows[index] for index in order])
            executions = stream([records[index] for index in order])
            _exit_code, output = run_audit(sched, executions, stream([delivery()]))
            outputs.add(output)
        self.assertEqual(len(outputs), 1)

    def test_working_directory_changes_nothing(self):
        with tempfile.TemporaryDirectory() as elsewhere, \
                tempfile.TemporaryDirectory() as inputs:
            paths = write_inputs(inputs, schedule(), stream([execution()]), stream([delivery()]))
            command = [sys.executable, "-m", "liveness_lab", "audit", "--schedule", paths[0],
                       "--executions", paths[1], "--deliveries", paths[2], "--as-of", AS_OF]
            environment = dict(os.environ, PYTHONPATH=REPO_ROOT)
            here = subprocess.run(command, capture_output=True, text=True,
                                  cwd=REPO_ROOT, env=environment)
            there = subprocess.run(command, capture_output=True, text=True,
                                   cwd=elsewhere, env=environment)
        self.assertEqual(here.returncode, there.returncode)
        self.assertEqual(here.stdout, there.stdout)
        self.assertNotEqual(here.stdout, "")

    def test_report_carries_no_path_or_host(self):
        _exit_code, output = run_audit(schedule(), stream([execution()]), stream([delivery()]))
        for forbidden in ("/tmp", "/home", os.uname().nodename, REPO_ROOT):
            self.assertNotIn(forbidden, output)


class SideEffects(unittest.TestCase):
    """Inputs are read and nothing else."""

    def test_sources_are_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = write_inputs(directory, schedule(), stream([execution()]), stream([delivery()]))
            before = {path: (_digest(path), os.stat(path).st_mtime_ns) for path in paths}
            run_audit_paths(*paths)
            after = {path: (_digest(path), os.stat(path).st_mtime_ns) for path in paths}
        self.assertEqual(before, after)

    def test_interruption_leaves_inputs_untouched(self):
        import signal
        with tempfile.TemporaryDirectory() as directory:
            paths = write_inputs(directory, schedule(), stream([execution()]), stream([delivery()]))
            before = {path: _digest(path) for path in paths}
            process = subprocess.Popen(
                [sys.executable, "-m", "liveness_lab", "audit", "--schedule", paths[0],
                 "--executions", paths[1], "--deliveries", paths[2], "--as-of", AS_OF],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=REPO_ROOT,
            )
            process.send_signal(signal.SIGKILL)
            process.wait(timeout=20)
            process.stdout.close()
            process.stderr.close()
            after = {path: _digest(path) for path in paths}
        self.assertEqual(before, after)

    def test_no_directory_is_created_beside_the_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = write_inputs(directory, schedule(), stream([execution()]), stream([delivery()]))
            before = sorted(os.listdir(directory))
            run_audit_paths(*paths)
            self.assertEqual(sorted(os.listdir(directory)), before)


class Formats(unittest.TestCase):
    """Both renderings carry the same counts."""

    def test_markdown_matches_the_json_counts(self):
        _exit_code, as_json = run_audit(schedule(), stream([execution()]), stream())
        _markdown_code, as_markdown = run_audit(
            schedule(), stream([execution()]), stream(), report_format="markdown"
        )
        report = parsed(as_json)
        self.assertIn(f"- Windows: {report['summary']['total_windows']}", as_markdown)
        self.assertIn(f"- Findings: {report['summary']['finding_count']}", as_markdown)
        for finding in report["findings"]:
            self.assertIn(finding["code"], as_markdown)

    def test_both_formats_use_the_same_exit_code(self):
        json_code, _json_output = run_audit(schedule(), stream([execution()]), stream())
        markdown_code, _markdown_output = run_audit(
            schedule(), stream([execution()]), stream(), report_format="markdown"
        )
        self.assertEqual(json_code, markdown_code)


class OutputBound(unittest.TestCase):
    """The report bound is checked on the complete encoding, before any byte leaves."""

    def test_oversized_report_is_refused(self):
        sys.path.insert(0, REPO_ROOT)
        from liveness_lab.errors import Refusal
        from liveness_lab.report import to_json
        oversized = {"report_version": 1, "as_of": AS_OF, "windows": [],
                     "findings": [{"filler": "y" * 1024} for _ in range(20_000)],
                     "summary": {}}
        with self.assertRaises(Refusal) as caught:
            to_json(oversized)
        self.assertEqual(caught.exception.code, "OUTPUT_LIMIT")


if __name__ == "__main__":
    unittest.main()
