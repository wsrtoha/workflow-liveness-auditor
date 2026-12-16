"""Reading the three input files, strictly.

Nothing here repairs input. Every check that fails raises a refusal, because a
laboratory that quietly accepts a malformed record and then prints a verdict is
worse than one that stops. The reader opens a path without following a symbolic
link, confirms through its own descriptor that it is an ordinary file, and
reads within a fixed bound. It never enumerates a directory, resolves a name on
the network or runs another program.
"""

import json
import os
import re
import stat

from .errors import (
    CONFIG_COVERAGE, CONFIG_LATENCY_BOUNDS, CONFIG_WINDOW_BOUNDS,
    CONFIG_WINDOW_OVERLAP, INPUT_DEPTH, INPUT_DUPLICATE_KEY, INPUT_ENCODING,
    INPUT_ID_FORMAT, INPUT_LIMIT, INPUT_PATH, INPUT_SCHEMA, INPUT_TYPE,
    INPUT_UNKNOWN_KEY, Refusal,
)
from .timeparse import parse_instant

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_RECORDS = 10_000
MAX_WINDOWS = 1_000
MAX_DEPTH = 12
MAX_ID_CHARS = 64
MAX_WINDOW_SECONDS = 86_400
MAX_GRACE_SECONDS = 86_400
MIN_AGE_SECONDS = 1
MAX_AGE_SECONDS = 604_800

ID_PATTERN = re.compile(r"\A[a-z][a-z0-9_-]{0,63}\Z")
EXECUTION_STATUSES = ("FAILED", "RUNNING", "SUCCESS")

WINDOW_KEYS = frozenset({
    "workflow_id", "window_id", "start", "end",
    "delivery_grace_s", "max_latency_s", "max_evidence_age_s",
})
COVERAGE_KEYS = frozenset({"from", "through"})
SCHEDULE_KEYS = frozenset({
    "schema_version", "windows", "execution_coverage", "delivery_coverage",
})
EXECUTION_KEYS = frozenset({
    "execution_id", "workflow_id", "window_id",
    "started_at", "ended_at", "status", "observed_at",
})
DELIVERY_KEYS = frozenset({
    "delivery_id", "execution_id", "workflow_id", "window_id",
    "delivered_at", "observed_at",
})
STREAM_KEYS = frozenset({"schema_version", "records"})


def _reject_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise Refusal(INPUT_DUPLICATE_KEY, "an object carried the same key twice")
        seen[key] = value
    return seen


def _reject_constant(_name):
    raise Refusal(INPUT_TYPE, "a number was NaN or infinite")


def _measure_depth(text: str) -> int:
    """Return the deepest bracket nesting in the raw document.

    Depth is measured on the text rather than on a parsed tree so that a
    document built to exhaust the interpreter stack is refused before any
    parser recurses into it.
    """
    depth = 0
    deepest = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif character in "]}":
            depth -= 1
    return deepest


def read_document(path: str) -> dict:
    """Open one input path and return its parsed object."""
    # O_NONBLOCK matters before the descriptor exists, not after. Opening a named
    # pipe with no writer blocks inside open itself, so a type check that runs
    # afterwards never gets to run. O_NOFOLLOW refuses a symbolic link, and the
    # type is still confirmed below through this descriptor rather than by name.
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise Refusal(INPUT_PATH, "an input path could not be opened as an ordinary file") from None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise Refusal(INPUT_PATH, "an input path was not an ordinary file")
        if info.st_size > MAX_FILE_BYTES:
            raise Refusal(INPUT_LIMIT, "an input file was larger than the permitted size")
        raw = b""
        while len(raw) <= MAX_FILE_BYTES:
            chunk = os.read(descriptor, 65_536)
            if not chunk:
                break
            raw += chunk
        if len(raw) > MAX_FILE_BYTES:
            raise Refusal(INPUT_LIMIT, "an input file was larger than the permitted size")
    finally:
        os.close(descriptor)

    if raw.startswith(b"\xef\xbb\xbf"):
        raise Refusal(INPUT_ENCODING, "an input file began with a byte order mark")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise Refusal(INPUT_ENCODING, "an input file was not valid UTF-8") from None
    if any(0xD800 <= ord(character) <= 0xDFFF for character in text):
        raise Refusal(INPUT_ENCODING, "an input file carried an unpaired surrogate")
    if _measure_depth(text) > MAX_DEPTH:
        raise Refusal(INPUT_DEPTH, "an input document was nested deeper than the limit")
    try:
        document = json.loads(
            text, object_pairs_hook=_reject_duplicates, parse_constant=_reject_constant
        )
    except Refusal:
        raise
    except ValueError:
        raise Refusal(INPUT_SCHEMA, "an input file was not a JSON document") from None
    if not isinstance(document, dict):
        raise Refusal(INPUT_SCHEMA, "an input document was not a JSON object")
    return document


def _check_keys(obj: object, allowed: frozenset, what: str) -> dict:
    if not isinstance(obj, dict):
        raise Refusal(INPUT_SCHEMA, f"{what} was not an object")
    unknown = set(obj) - allowed
    if unknown:
        raise Refusal(INPUT_UNKNOWN_KEY, f"{what} carried a key the schema does not define")
    missing = allowed - set(obj)
    if missing:
        raise Refusal(INPUT_SCHEMA, f"{what} was missing a required key")
    return obj


def _integer(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refusal(INPUT_TYPE, f"{what} was not an integer")
    return value


def _identifier(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise Refusal(INPUT_TYPE, f"{what} was not a string")
    if len(value) > MAX_ID_CHARS or ID_PATTERN.match(value) is None:
        raise Refusal(INPUT_ID_FORMAT, f"{what} did not match the permitted identifier pattern")
    return value


def _schema_version(document: dict) -> None:
    if _integer(document.get("schema_version"), "a schema version") != 1:
        raise Refusal(INPUT_SCHEMA, "a document declared an unsupported schema version")


def _coverage(obj: object, as_of: int, what: str) -> dict:
    _check_keys(obj, COVERAGE_KEYS, what)
    start = parse_instant(obj["from"])
    through = parse_instant(obj["through"])
    if start > through:
        raise Refusal(CONFIG_COVERAGE, f"{what} began after it ended")
    if through > as_of:
        raise Refusal(CONFIG_COVERAGE, f"{what} reached past the evaluation instant")
    return {"from": start, "through": through}


def load_schedule(path: str, as_of: int) -> dict:
    """Return the validated schedule: windows and the two coverage intervals."""
    document = read_document(path)
    _check_keys(document, SCHEDULE_KEYS, "the schedule")
    _schema_version(document)
    raw_windows = document["windows"]
    if not isinstance(raw_windows, list):
        raise Refusal(INPUT_SCHEMA, "the schedule window list was not an array")
    if len(raw_windows) > MAX_WINDOWS:
        raise Refusal(INPUT_LIMIT, "the schedule held more windows than the limit")

    windows = []
    seen = set()
    for raw in raw_windows:
        _check_keys(raw, WINDOW_KEYS, "a window")
        workflow_id = _identifier(raw["workflow_id"], "a workflow identifier")
        window_id = _identifier(raw["window_id"], "a window identifier")
        key = (workflow_id, window_id)
        if key in seen:
            raise Refusal(INPUT_SCHEMA, "two windows shared one workflow and window identifier")
        seen.add(key)
        start = parse_instant(raw["start"])
        end = parse_instant(raw["end"])
        if start >= end:
            raise Refusal(CONFIG_WINDOW_BOUNDS, "a window did not start before it ended")
        if end - start > MAX_WINDOW_SECONDS:
            raise Refusal(CONFIG_WINDOW_BOUNDS, "a window lasted longer than the limit")
        grace = _integer(raw["delivery_grace_s"], "a delivery grace period")
        latency = _integer(raw["max_latency_s"], "a maximum latency")
        age = _integer(raw["max_evidence_age_s"], "a maximum evidence age")
        if not 0 <= grace <= MAX_GRACE_SECONDS:
            raise Refusal(CONFIG_LATENCY_BOUNDS, "a delivery grace period was outside its bounds")
        if not 0 <= latency <= MAX_GRACE_SECONDS:
            raise Refusal(CONFIG_LATENCY_BOUNDS, "a maximum latency was outside its bounds")
        if latency > grace:
            raise Refusal(CONFIG_LATENCY_BOUNDS, "a maximum latency exceeded its delivery grace period")
        if not MIN_AGE_SECONDS <= age <= MAX_AGE_SECONDS:
            raise Refusal(CONFIG_LATENCY_BOUNDS, "a maximum evidence age was outside its bounds")
        windows.append({
            "workflow_id": workflow_id, "window_id": window_id,
            "start": start, "end": end, "deadline": end + grace,
            "delivery_grace_s": grace, "max_latency_s": latency,
            "max_evidence_age_s": age,
        })

    by_workflow = {}
    for window in windows:
        by_workflow.setdefault(window["workflow_id"], []).append(window)
    for group in by_workflow.values():
        group.sort(key=lambda window: window["start"])
        for earlier, later in zip(group, group[1:]):
            if later["start"] < earlier["end"]:
                raise Refusal(CONFIG_WINDOW_OVERLAP, "two windows of one workflow overlapped")

    return {
        "windows": windows,
        "execution_coverage": _coverage(document["execution_coverage"], as_of, "the execution coverage"),
        "delivery_coverage": _coverage(document["delivery_coverage"], as_of, "the delivery coverage"),
    }


def _records(path: str, keys: frozenset, what: str) -> list:
    document = read_document(path)
    _check_keys(document, STREAM_KEYS, what)
    _schema_version(document)
    raw = document["records"]
    if not isinstance(raw, list):
        raise Refusal(INPUT_SCHEMA, f"{what} record list was not an array")
    if len(raw) > MAX_RECORDS:
        raise Refusal(INPUT_LIMIT, f"{what} held more records than the limit")
    for item in raw:
        _check_keys(item, keys, f"a record of {what}")
    return raw


def load_executions(path: str) -> list:
    """Return the validated execution records."""
    out = []
    for raw in _records(path, EXECUTION_KEYS, "the execution stream"):
        status = raw["status"]
        if status not in EXECUTION_STATUSES:
            raise Refusal(INPUT_SCHEMA, "an execution carried a status outside the closed set")
        ended = raw["ended_at"]
        if status == "RUNNING":
            if ended is not None:
                raise Refusal(INPUT_SCHEMA, "a running execution carried an end instant")
            ended_at = None
        else:
            if ended is None:
                raise Refusal(INPUT_SCHEMA, "a terminal execution carried no end instant")
            ended_at = parse_instant(ended)
        started_at = parse_instant(raw["started_at"])
        observed_at = parse_instant(raw["observed_at"])
        if ended_at is not None and started_at > ended_at:
            raise Refusal(INPUT_SCHEMA, "an execution ended before it started")
        latest_event = ended_at if ended_at is not None else started_at
        if latest_event > observed_at:
            raise Refusal(INPUT_SCHEMA, "an execution was observed before it happened")
        out.append({
            "record_kind": "execution",
            "record_id": _identifier(raw["execution_id"], "an execution identifier"),
            "workflow_id": _identifier(raw["workflow_id"], "a workflow identifier"),
            "window_id": _identifier(raw["window_id"], "a window identifier"),
            "started_at": started_at, "ended_at": ended_at,
            "status": status, "observed_at": observed_at,
        })
    return out


def load_deliveries(path: str) -> list:
    """Return the validated delivery records."""
    out = []
    for raw in _records(path, DELIVERY_KEYS, "the delivery stream"):
        delivered_at = parse_instant(raw["delivered_at"])
        observed_at = parse_instant(raw["observed_at"])
        if delivered_at > observed_at:
            raise Refusal(INPUT_SCHEMA, "a delivery was observed before it happened")
        out.append({
            "record_kind": "delivery",
            "record_id": _identifier(raw["delivery_id"], "a delivery identifier"),
            "execution_id": _identifier(raw["execution_id"], "an execution identifier"),
            "workflow_id": _identifier(raw["workflow_id"], "a workflow identifier"),
            "window_id": _identifier(raw["window_id"], "a window identifier"),
            "delivered_at": delivered_at, "observed_at": observed_at,
        })
    return out
