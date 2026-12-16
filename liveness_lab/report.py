"""Rendering the report, deterministically.

The same inputs produce the same bytes. Arrays may arrive in any order, the
working directory does not matter, and the actual time of day is never read, so
two runs that differ only in those ways print identical output. The report
carries no path, no host name, no file modification time and no elapsed time,
because each of those would make the output depend on where it ran.
"""

import json

from .errors import OUTPUT_LIMIT, Refusal
from .timeparse import format_instant

MAX_OUTPUT_BYTES = 16 * 1024 * 1024
REPORT_VERSION = 1


def build(result: dict, as_of: int) -> dict:
    """Return the closed report object."""
    return {
        "report_version": REPORT_VERSION,
        "as_of": format_instant(as_of),
        "windows": result["windows"],
        "findings": result["findings"],
        "coverage": result["coverage"],
        "summary": result["summary"],
    }


def to_json(report: dict) -> str:
    """Return the canonical encoding, checked against the output bound."""
    text = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    if len(text.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise Refusal(OUTPUT_LIMIT, "the report was larger than the permitted size")
    return text


def _escape(value) -> str:
    if value is None:
        return "-"
    return str(value).replace("|", r"\|")


def _ratio(ratio) -> str:
    return "-" if ratio is None else f"{ratio['numerator']}/{ratio['denominator']}"


def _stream(block) -> str:
    if not block["applicable"]:
        return "not needed"
    state = "complete" if block["complete"] else "incomplete"
    return f"{block['covered_s']}/{block['required_s']} s, {state}"


IDENTITY_FIELDS = ("code", "workflow_id", "window_id", "record_kind", "record_id", "count")


def to_markdown(report: dict) -> str:
    """Return the same content as tables, with the same counts and details."""
    lines = [
        "# Workflow liveness report",
        "",
        f"Evaluated at {report['as_of']}.",
        "",
        "## Windows",
        "",
        "| workflow | window | status | latency_s | execution coverage | delivery coverage |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for window in report["windows"]:
        lines.append(
            f"| {_escape(window['workflow_id'])} | {_escape(window['window_id'])} "
            f"| {window['status']} | {_escape(window['latency_s'])} "
            f"| {_stream(window['coverage']['execution'])} | {_stream(window['coverage']['delivery'])} |"
        )
    lines += ["", "## Findings", ""]
    if not report["findings"]:
        lines.append("None.")
    else:
        lines += [
            "| code | workflow | window | record kind | record | count | detail |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for finding in report["findings"]:
            detail = ", ".join(
                f"{key}={finding[key]}" for key in sorted(finding) if key not in IDENTITY_FIELDS
            ) or "-"
            lines.append(
                f"| {finding['code']} | {_escape(finding['workflow_id'])} "
                f"| {_escape(finding['window_id'])} | {finding['record_kind']} "
                f"| {_escape(finding['record_id'])} | {finding['count']} | {_escape(detail)} |"
            )
    lines += ["", "## Coverage", "", "| stream | windows needing it | complete | covered/required s | ratio |",
              "| --- | --- | --- | --- | --- |"]
    for stream in ("execution", "delivery"):
        block = report["coverage"][stream]
        lines.append(
            f"| {stream} | {block['applicable_windows']} | {block['complete_windows']} "
            f"| {block['covered_s']}/{block['required_s']} | {_ratio(block['ratio'])} |"
        )
    summary = report["summary"]
    lines += [
        "",
        "## Summary",
        "",
        f"- Windows: {summary['total_windows']}",
        "- Status counts: " + ", ".join(f"{k} {v}" for k, v in summary["status_counts"].items()),
        f"- Decided: {summary['evaluated_windows']}",
        f"- Deferred as unknown or pending: {summary['deferred_windows']}",
        f"- Windows that needed coverage: {summary['eligible_windows']}",
        f"- Windows with complete observation coverage: {summary['complete_evidence_windows']} "
        f"(rate {_ratio(summary['complete_evidence_rate'])})",
        f"- Findings: {summary['finding_count']} "
        f"({summary['window_finding_count']} about scheduled windows, {summary['global_finding_count']} global)",
        f"- Healthy among decided windows: {_ratio(summary['health_rate'])}",
    ]
    if summary["reason"] is not None:
        lines.append(f"- Reason: {summary['reason']}")
    text = "\n".join(lines) + "\n"
    if len(text.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise Refusal(OUTPUT_LIMIT, "the report was larger than the permitted size")
    return text


def exit_code(report: dict) -> int:
    """Return the process exit code for one finished report.

    Zero means every window is healthy or still pending and nothing was found.
    Three means at least one window could not be decided, which includes the
    case of a schedule with no windows at all. One means the evaluation reached
    a decision and that decision is not clean. Two never comes from here. It
    belongs to refusals, which print no report.
    """
    if report["summary"]["reason"] == "NO_WINDOWS":
        return 3
    statuses = [window["status"] for window in report["windows"]]
    if "UNKNOWN" in statuses:
        return 3
    if report["findings"] or any(status not in ("HEALTHY", "PENDING") for status in statuses):
        return 1
    return 0
