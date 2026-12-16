"""Command line entry point.

One command, five arguments, no configuration file and no environment
variable in the decision path. The evaluation instant is supplied by the
caller rather than read from the clock, so a run in a year's time over the
same inputs prints the same bytes.
"""

import sys

from . import __version__
from .errors import INPUT_SCHEMA, Refusal, error_object
from .evaluate import evaluate
from .inputs import load_deliveries, load_executions, load_schedule
from .report import build, exit_code, to_json, to_markdown
from .timeparse import parse_instant

USAGE = (
    "usage: python3 -m liveness_lab audit --schedule PATH --executions PATH "
    "--deliveries PATH --as-of YYYY-MM-DDTHH:MM:SSZ [--format json|markdown]"
)
OPTIONS = ("--schedule", "--executions", "--deliveries", "--as-of", "--format")


def _parse_arguments(argv):
    if len(argv) < 1 or argv[0] != "audit":
        raise Refusal(INPUT_SCHEMA, "the only command is audit")
    values = {}
    rest = argv[1:]
    while rest:
        name = rest[0]
        if name not in OPTIONS:
            raise Refusal(INPUT_SCHEMA, "an argument was not one the command accepts")
        if len(rest) < 2:
            raise Refusal(INPUT_SCHEMA, "an argument was given without a value")
        if name in values:
            raise Refusal(INPUT_SCHEMA, "an argument was given twice")
        values[name] = rest[1]
        rest = rest[2:]
    values.setdefault("--format", "json")
    for required in ("--schedule", "--executions", "--deliveries", "--as-of"):
        if required not in values:
            raise Refusal(INPUT_SCHEMA, "a required argument was missing")
    if values["--format"] not in ("json", "markdown"):
        raise Refusal(INPUT_SCHEMA, "the report format was not json or markdown")
    return values


def run(argv) -> int:
    """Evaluate one set of inputs and print one report."""
    try:
        values = _parse_arguments(argv)
        as_of = parse_instant(values["--as-of"])
        schedule = load_schedule(values["--schedule"], as_of)
        executions = load_executions(values["--executions"])
        deliveries = load_deliveries(values["--deliveries"])
        if not schedule["windows"] and (executions or deliveries):
            raise Refusal(INPUT_SCHEMA, "a schedule with no windows carried records")
        result = evaluate(schedule, executions, deliveries, as_of)
        report = build(result, as_of)
        text = to_json(report) if values["--format"] == "json" else to_markdown(report)
    except Refusal as refusal:
        sys.stdout.write(
            __import__("json").dumps(
                error_object(refusal), sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            + "\n"
        )
        return 2
    sys.stdout.write(text)
    return exit_code(report)


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] in ("--help", "-h"):
        sys.stdout.write(USAGE + "\n")
        return 0
    if argv and argv[0] == "--version":
        sys.stdout.write(__version__ + "\n")
        return 0
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
