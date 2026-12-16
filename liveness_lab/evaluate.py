"""The decision table, applied one window at a time.

Two ideas govern everything below. The first is that a verdict is chosen by an
ordered table where the first applicable rule wins, so a window never carries
two primary verdicts. The second is that findings are independent of the
verdict: a window can be healthy and still report a duplicate record, and a
window in conflict still reports the failure that sits underneath the conflict.
Nothing here reads the clock. The evaluation instant arrives as an argument.
"""

import json

from .inputs import MAX_RECORDS

DUPLICATE_RECORD = "DUPLICATE_RECORD"
CONFLICTING_RECORD = "CONFLICTING_RECORD"
FUTURE_EVIDENCE = "FUTURE_EVIDENCE"
STALE_EVIDENCE = "STALE_EVIDENCE"
UNKNOWN_WINDOW = "UNKNOWN_WINDOW"
OUTSIDE_WINDOW = "OUTSIDE_WINDOW"
ORPHAN_DELIVERY = "ORPHAN_DELIVERY"
CORRELATION_MISMATCH = "CORRELATION_MISMATCH"
MULTIPLE_EXECUTIONS = "MULTIPLE_EXECUTIONS"
MULTIPLE_DELIVERIES = "MULTIPLE_DELIVERIES"
NEGATIVE_LATENCY = "NEGATIVE_LATENCY"
LATE_DELIVERY = "LATE_DELIVERY"
EXECUTION_FAILED = "EXECUTION_FAILED"
EXECUTION_INCOMPLETE = "EXECUTION_INCOMPLETE"
MISSED_EXECUTION = "MISSED_EXECUTION"
MISSING_DELIVERY = "MISSING_DELIVERY"
INSUFFICIENT_COVERAGE = "INSUFFICIENT_COVERAGE"

MAX_FINDINGS = 30_000

STATUSES = (
    "CONFLICT", "UNKNOWN", "FAILED", "INCOMPLETE", "PENDING",
    "MISSED", "MISSING_DELIVERY", "LATE", "HEALTHY",
)
DECISIVE = frozenset({"CONFLICT", "FAILED", "INCOMPLETE", "MISSED", "MISSING_DELIVERY", "LATE", "HEALTHY"})


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _body(record: dict) -> str:
    """Return the canonical body of a record, with its identity removed.

    Two records share an identity when their identifier matches. They are the
    same record only when everything else matches too. Comparing the canonical
    body makes that test exact and independent of the order the keys arrived in.
    """
    without_identity = {k: v for k, v in record.items() if k != "record_id"}
    return _canonical(without_identity)


class Finding:
    """One thing worth reporting about one record or one window."""

    __slots__ = ("code", "workflow_id", "window_id", "record_kind", "record_id", "detail")

    def __init__(self, code, workflow_id, window_id, record_kind, record_id, detail=None):
        self.code = code
        self.workflow_id = workflow_id
        self.window_id = window_id
        self.record_kind = record_kind
        self.record_id = record_id
        self.detail = detail or {}

    def as_dict(self, count=1) -> dict:
        out = {
            "code": self.code,
            "workflow_id": self.workflow_id,
            "window_id": self.window_id,
            "record_kind": self.record_kind,
            "record_id": self.record_id,
            "count": count,
        }
        out.update(self.detail)
        return out


def _sort_key(finding: dict):
    return (
        finding["workflow_id"] or "",
        finding["window_id"] or "",
        finding["code"],
        finding["record_kind"],
        finding["record_id"] or "",
        _canonical(finding),
    )


def _collapse_findings(findings: list) -> list:
    """Merge identical findings into one entry with an explicit count."""
    counts = {}
    for finding in findings:
        key = _canonical(finding.as_dict(count=0))
        if key in counts:
            counts[key][1] += 1
        else:
            counts[key] = [finding, 1]
    merged = [finding.as_dict(count=count) for finding, count in counts.values()]
    merged.sort(key=_sort_key)
    return merged


def _identity_pass(records: list, kind: str, windows: dict, findings: list):
    """Group one stream by identifier and return the records that survive.

    Identifiers are typed by stream: an execution and a delivery that share an
    identifier are different records. Exact repeats are noted and kept once.
    An identifier carrying two different bodies is quarantined, and every
    window its variants claimed keeps the conflict. A claim on a window the
    schedule does not hold is reported once, with null workflow and window keys.
    """
    groups = {}
    for record in records:
        groups.setdefault(record["record_id"], []).append(record)

    kept, conflicted_windows = [], set()
    for record_id in sorted(groups):
        bodies = {}
        for record in groups[record_id]:
            bodies.setdefault(_body(record), []).append(record)

        def claim(record):
            key = (record["workflow_id"], record["window_id"])
            return key if key in windows else (None, None)

        claims = sorted({claim(record) for record in groups[record_id]}, key=lambda k: (k[0] or "", k[1] or ""))
        if (None, None) in claims:
            findings.append(Finding(UNKNOWN_WINDOW, None, None, kind, record_id))
            if kind == "delivery":
                findings.append(Finding(ORPHAN_DELIVERY, None, None, kind, record_id))
        for body in sorted(bodies):
            repeats = bodies[body]
            if len(repeats) > 1:
                workflow_id, window_id = claim(repeats[0])
                findings.append(Finding(
                    DUPLICATE_RECORD, workflow_id, window_id, kind, record_id,
                    {"occurrence_count": len(repeats)},
                ))
        if len(bodies) > 1:
            for workflow_id, window_id in claims:
                findings.append(Finding(
                    CONFLICTING_RECORD, workflow_id, window_id, kind, record_id,
                    {"variant_count": len(bodies)},
                ))
                if workflow_id is not None:
                    conflicted_windows.add((workflow_id, window_id))
            continue
        only = next(iter(bodies.values()))[0]
        if claim(only) != (None, None):
            kept.append(only)
    return kept, conflicted_windows


def _event_instants(record: dict) -> tuple:
    if record["record_kind"] == "execution":
        times = [record["started_at"], record["observed_at"]]
        if record["ended_at"] is not None:
            times.append(record["ended_at"])
        return tuple(times)
    return (record["delivered_at"], record["observed_at"])


def _stream_block(applicable, interval, start, through):
    if not applicable:
        return {"applicable": False, "required_s": 0, "covered_s": 0, "complete": True, "ratio": None}
    required = max(0, through - start + 1)
    low = max(interval["from"], start)
    high = min(interval["through"], through)
    covered = max(0, high - low + 1)
    complete = interval["from"] <= start and interval["through"] >= through
    return {
        "applicable": True, "required_s": required, "covered_s": covered, "complete": complete,
        "ratio": None if required == 0 else {"numerator": covered, "denominator": required},
    }


def evaluate(schedule: dict, executions: list, deliveries: list, as_of: int) -> dict:
    """Return the complete report structure for one evaluation instant."""
    windows = {(w["workflow_id"], w["window_id"]): w for w in schedule["windows"]}
    findings = []
    kept_executions, conflicted_a = _identity_pass(executions, "execution", windows, findings)
    kept_deliveries, conflicted_b = _identity_pass(deliveries, "delivery", windows, findings)
    conflicted = conflicted_a | conflicted_b

    by_window_executions = {key: [] for key in windows}
    by_window_deliveries = {key: [] for key in windows}
    for record in kept_executions:
        by_window_executions[(record["workflow_id"], record["window_id"])].append(record)
    for record in kept_deliveries:
        by_window_deliveries[(record["workflow_id"], record["window_id"])].append(record)
    quarantined_executions = {}
    for record in executions:
        quarantined_executions.setdefault((record["workflow_id"], record["window_id"]), set())
    for finding in findings:
        if finding.code == CONFLICTING_RECORD and finding.record_kind == "execution" and finding.workflow_id:
            quarantined_executions.setdefault((finding.workflow_id, finding.window_id), set()).add(finding.record_id)

    # Every schema-valid claim on a window counts toward multiplicity, quarantined
    # or not, so that no record is picked while a second identity exists.
    claimed = {key: {"execution": set(), "delivery": set()} for key in windows}
    for record in executions + deliveries:
        key = (record["workflow_id"], record["window_id"])
        if key in claimed:
            claimed[key][record["record_kind"]].add(record["record_id"])

    window_reports = []
    for key in sorted(windows):
        window_reports.append(_evaluate_window(
            windows[key], by_window_executions[key], by_window_deliveries[key],
            quarantined_executions.get(key, set()), schedule, as_of, findings, key in conflicted,
            claimed[key],
        ))

    if len(findings) > MAX_FINDINGS:
        from .errors import INPUT_LIMIT, Refusal
        raise Refusal(INPUT_LIMIT, "the evaluation produced more findings than the limit")

    merged = _collapse_findings(findings)
    return {
        "windows": window_reports,
        "findings": merged,
        "coverage": _aggregate_coverage(window_reports),
        "summary": _summarize(window_reports, merged, bool(windows), as_of),
    }


def _evaluate_window(window, executions, deliveries, quarantined_ids, schedule, as_of, findings, quarantined_here,
                     claimed):
    workflow_id = window["workflow_id"]
    window_id = window["window_id"]
    start, end, deadline = window["start"], window["end"], window["deadline"]

    def note(code, record=None, detail=None):
        findings.append(Finding(
            code, workflow_id, window_id,
            record["record_kind"] if record else "window",
            record["record_id"] if record else None, detail,
        ))

    # Exclusion sets hold typed keys, so an execution and a delivery that share
    # an identifier never exclude each other.
    future, stale, outside = set(), set(), set()
    for record in executions + deliveries:
        typed = (record["record_kind"], record["record_id"])
        if any(instant > as_of for instant in _event_instants(record)):
            future.add(typed)
            note(FUTURE_EVIDENCE, record)
        elif as_of - record["observed_at"] > window["max_evidence_age_s"]:
            stale.add(typed)
            note(STALE_EVIDENCE, record)
    for record in executions:
        if not start <= record["started_at"] < end:
            outside.add(("execution", record["record_id"]))
            note(OUTSIDE_WINDOW, record)
    excluded = future | stale | outside

    valid_executions = [r for r in executions if ("execution", r["record_id"]) not in excluded]
    for record in valid_executions:
        if record["status"] == "FAILED":
            note(EXECUTION_FAILED, record)

    # Multiplicity is counted on attributable identities before any pair is chosen,
    # whatever their freshness.
    execution_ids = sorted(claimed["execution"])
    delivery_ids = sorted(claimed["delivery"])
    if len(execution_ids) > 1:
        note(MULTIPLE_EXECUTIONS, None, {"execution_count": len(execution_ids)})
    if len(delivery_ids) > 1:
        note(MULTIPLE_DELIVERIES, None, {"delivery_count": len(delivery_ids)})

    # Correlation is a structural fact: a delivery that names no execution of its
    # window, or names one that did not succeed, contradicts the record whether or
    # not either record is fresh. A delivery naming a quarantined execution is
    # left to the conflict that quarantine already holds.
    by_id = {r["record_id"]: r for r in executions}
    mismatched = False
    for record in deliveries:
        if record["execution_id"] in quarantined_ids:
            continue
        target = by_id.get(record["execution_id"])
        if target is None or target["status"] != "SUCCESS":
            note(CORRELATION_MISMATCH, record)
            mismatched = True
        elif record["delivered_at"] < target["ended_at"]:
            note(NEGATIVE_LATENCY, record)
            mismatched = True

    chosen_execution = None
    if len(execution_ids) == 1 and len(valid_executions) == 1 and valid_executions[0]["status"] == "SUCCESS":
        chosen_execution = valid_executions[0]
    valid_deliveries = [
        r for r in deliveries
        if ("delivery", r["record_id"]) not in excluded and chosen_execution is not None
        and r["execution_id"] == chosen_execution["record_id"]
        and r["delivered_at"] >= chosen_execution["ended_at"]
    ]
    chosen_delivery = valid_deliveries[0] if len(delivery_ids) == 1 and len(valid_deliveries) == 1 else None
    latency = None
    if chosen_delivery is not None:
        latency = chosen_delivery["delivered_at"] - chosen_execution["ended_at"]

    coverage = _coverage_for_window(window, chosen_execution, chosen_delivery, valid_executions, schedule, as_of)
    if not coverage["complete"]:
        note(INSUFFICIENT_COVERAGE)

    status = _decide(
        window, as_of, future, stale, outside, mismatched, execution_ids, delivery_ids,
        valid_executions, chosen_execution, chosen_delivery, latency, coverage, quarantined_here,
    )
    if status == "INCOMPLETE":
        note(EXECUTION_INCOMPLETE, [r for r in valid_executions if r["status"] == "RUNNING"][0])
    if status == "MISSED":
        note(MISSED_EXECUTION)
    if status == "MISSING_DELIVERY":
        note(MISSING_DELIVERY)
    if chosen_delivery is not None and (latency > window["max_latency_s"] or chosen_delivery["delivered_at"] > deadline):
        note(LATE_DELIVERY, chosen_delivery, {"latency_s": latency})

    return {
        "workflow_id": workflow_id, "window_id": window_id, "status": status,
        "coverage": coverage, "latency_s": latency,
    }


def _coverage_for_window(window, chosen_execution, chosen_delivery, valid_executions, schedule, as_of):
    """Required coverage follows the decision the window needs.

    The execution stream is needed for every window that has started. It runs
    to the deadline when one valid success exists, because the delivery outcome
    is then still being decided, and to the window end otherwise: for an absent,
    failed or still running execution the question is what happened inside the
    window. The delivery stream is needed only when one valid success exists.
    Records observed after the window end extend their own stream's interval.
    """
    start, end, deadline = window["start"], window["end"], window["deadline"]
    if as_of < start:
        blocks = {
            "execution": _stream_block(False, None, start, start),
            "delivery": _stream_block(False, None, start, start),
        }
        blocks["complete"] = True
        return blocks
    success = chosen_execution is not None
    exec_through = min(as_of, deadline) if success else min(as_of, end)
    for record in valid_executions:
        if record["observed_at"] > end:
            exec_through = max(exec_through, min(as_of, record["observed_at"]))
    delivery_through = min(as_of, deadline)
    if chosen_delivery is not None and chosen_delivery["observed_at"] > end:
        delivery_through = max(delivery_through, min(as_of, chosen_delivery["observed_at"]))
    blocks = {
        "execution": _stream_block(True, schedule["execution_coverage"], start, exec_through),
        "delivery": _stream_block(success, schedule["delivery_coverage"], start, delivery_through),
    }
    blocks["complete"] = blocks["execution"]["complete"] and blocks["delivery"]["complete"]
    return blocks


def _decide(window, as_of, future, stale, outside, mismatched, execution_ids, delivery_ids,
            valid_executions, chosen_execution, chosen_delivery, latency, coverage, quarantined_here):
    end, deadline = window["end"], window["deadline"]
    # 1 CONFLICT
    if quarantined_here or future or outside or mismatched or len(execution_ids) > 1 or len(delivery_ids) > 1:
        return "CONFLICT"
    # 2 UNKNOWN
    if stale or not coverage["complete"]:
        return "UNKNOWN"
    # 3 FAILED
    if len(valid_executions) == 1 and valid_executions[0]["status"] == "FAILED":
        return "FAILED"
    # 4 INCOMPLETE, or still open
    if len(valid_executions) == 1 and valid_executions[0]["status"] == "RUNNING":
        return "INCOMPLETE" if as_of >= end else "PENDING"
    # 5 PENDING
    if as_of < end or (chosen_execution is not None and as_of < deadline):
        return "PENDING"
    # 6 MISSED
    if not valid_executions:
        return "MISSED"
    # 7 MISSING_DELIVERY
    if chosen_execution is not None and chosen_delivery is None:
        return "MISSING_DELIVERY"
    # 8 LATE
    if chosen_delivery is not None and (latency > window["max_latency_s"] or chosen_delivery["delivered_at"] > deadline):
        return "LATE"
    # 9 HEALTHY
    return "HEALTHY"


def _aggregate_coverage(window_reports):
    out = {}
    for stream in ("execution", "delivery"):
        blocks = [r["coverage"][stream] for r in window_reports if r["coverage"][stream]["applicable"]]
        required = sum(b["required_s"] for b in blocks)
        covered = sum(b["covered_s"] for b in blocks)
        out[stream] = {
            "applicable_windows": len(blocks),
            "complete_windows": sum(1 for b in blocks if b["complete"]),
            "required_s": required, "covered_s": covered,
            "ratio": None if required == 0 else {"numerator": covered, "denominator": required},
        }
    return out


def _summarize(window_reports, findings, has_windows, as_of):
    counts = {status: 0 for status in STATUSES}
    for report in window_reports:
        counts[report["status"]] += 1
    decisive = sum(counts[status] for status in DECISIVE)
    eligible = [r for r in window_reports if r["coverage"]["execution"]["applicable"]]
    complete = sum(1 for r in eligible if r["coverage"]["complete"])
    global_findings = sum(f["count"] for f in findings if f["window_id"] is None)
    total_findings = sum(f["count"] for f in findings)
    return {
        "total_windows": len(window_reports),
        "status_counts": counts,
        "evaluated_windows": decisive,
        "deferred_windows": counts["UNKNOWN"] + counts["PENDING"],
        "eligible_windows": len(eligible),
        "complete_evidence_windows": complete,
        "complete_evidence_rate": None if not eligible else {"numerator": complete, "denominator": len(eligible)},
        "finding_count": total_findings,
        "global_finding_count": global_findings,
        "window_finding_count": total_findings - global_findings,
        "health_rate": None if decisive == 0 else {"numerator": counts["HEALTHY"], "denominator": decisive},
        "reason": None if has_windows else "NO_WINDOWS",
    }
