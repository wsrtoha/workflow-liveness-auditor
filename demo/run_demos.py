"""Runs every demonstration scenario and records what happened.

Each scenario is evaluated by the real command, as a separate process, and its
exit code and window statuses are compared with demo/expected.json. The
results are written to an output directory chosen by the caller, never into
the repository. Two output files are produced, results.json and summary.md,
and both are byte-identical on every run because nothing in them depends on
the clock, the machine or the order the scenarios were read in.

Two entries are LIMITATION rather than PASS. They are not checks. They state
what this laboratory does not do, so that a reader does not take a clean
result for more than it is.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

LIMITATIONS = [
    ("no-live-system",
     "The laboratory reads recorded synthetic evidence at an instant the caller "
     "supplies. It does not observe a running system and says nothing about one."),
    ("no-remediation",
     "A finding is reported and nothing else happens. There is no retry, no "
     "alert, no repair and no write to any input."),
]


def run_scenario(entry):
    folder = os.path.join(HERE, "scenarios", entry["scenario"])
    finished = subprocess.run(
        [sys.executable, "-m", "liveness_lab", "audit",
         "--schedule", os.path.join(folder, "schedule.json"),
         "--executions", os.path.join(folder, "executions.json"),
         "--deliveries", os.path.join(folder, "deliveries.json"),
         "--as-of", entry["as_of"]],
        capture_output=True, text=True, cwd=ROOT,
    )
    report = json.loads(finished.stdout)
    observed = {window["window_id"]: window["status"] for window in report["windows"]}
    passed = finished.returncode == entry["expect_exit"] and observed == entry["expect_status"]
    return {
        "scenario": entry["scenario"],
        "title": entry["title"],
        "result": "PASS" if passed else "FAIL",
        "exit_code": finished.returncode,
        "expected_exit_code": entry["expect_exit"],
        "statuses": observed,
        "expected_statuses": entry["expect_status"],
        "finding_codes": sorted({finding["code"] for finding in report["findings"]}),
    }


def main(argv):
    if len(argv) != 1:
        sys.stderr.write("usage: python3 demo/run_demos.py OUTDIR\n")
        return 1
    outdir = argv[0]
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(HERE, "expected.json"), encoding="utf-8") as handle:
        expected = json.load(handle)

    results = [run_scenario(entry) for entry in sorted(expected["scenarios"], key=lambda e: e["scenario"])]
    for key, statement in LIMITATIONS:
        results.append({"scenario": key, "title": statement, "result": "LIMITATION"})

    counts = {label: sum(1 for item in results if item["result"] == label)
              for label in ("PASS", "FAIL", "LIMITATION")}
    with open(os.path.join(outdir, "results.json"), "w", encoding="utf-8", newline="") as handle:
        handle.write(json.dumps({"counts": counts, "results": results},
                                indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    lines = ["# Demonstration results", "",
             f"{counts['PASS']} PASS, {counts['FAIL']} FAIL, {counts['LIMITATION']} LIMITATION.", "",
             "| scenario | result | exit | statuses |", "| --- | --- | --- | --- |"]
    for item in results:
        if item["result"] == "LIMITATION":
            lines.append(f"| {item['scenario']} | LIMITATION | - | {item['title']} |")
            continue
        shown = ", ".join(f"{k} {v}" for k, v in sorted(item["statuses"].items())) or "no windows"
        lines.append(f"| {item['scenario']} | {item['result']} | {item['exit_code']} | {shown} |")
    with open(os.path.join(outdir, "summary.md"), "w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join(lines) + "\n")

    sys.stdout.write(f"{counts['PASS']} PASS, {counts['FAIL']} FAIL, {counts['LIMITATION']} LIMITATION\n")
    return 0 if counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
