# Workflow Liveness Auditor (synthetic evidence)

An offline reference lab for one question: did a scheduled workflow actually deliver, or did it only report that it ran? An execution that ends with SUCCESS proves that the execution finished. It does not prove that its result arrived. This lab keeps those two facts apart.

It reads three JSON files: a schedule of expected execution windows, a stream of execution records and a stream of delivery records. It evaluates them at one instant that the caller supplies and prints a single report. It runs on the Python 3.11+ standard library on Linux. No network, no services, no dependencies at run time.

> **Scope and maturity.** Every record is synthetic and every identifier is a neutral token. The lab never reads the clock, so the same inputs and the same `--as-of` always print the same bytes. It reads recorded evidence and says nothing about any running system. "Coverage" means the caller's assertion that an input stream is complete for an interval, not a measurement of uptime or health. HEALTHY means one window met the rules below for the evidence given. It is not an approval, a sign-off or a clearance, and no exit code is one either.

## Example in action

The demonstrations run the real command against nine synthetic scenarios:

```
python3 -I demo/run_demos.py /tmp/liveness-demo
```

Excerpt from the committed [`demo/results/summary.md`](demo/results/summary.md):

| scenario | result | exit | statuses |
| --- | --- | --- | --- |
| pending-before-deadline | PASS | 0 | w-0201 PENDING |
| missing-after-deadline | PASS | 1 | w-0201 MISSING_DELIVERY |
| stale-evidence | PASS | 3 | w-0301 UNKNOWN |
| coverage-gap | PASS | 3 | w-0401 UNKNOWN |

The first two rows are the same successful execution seen at two instants. Before its delivery deadline it is pending. After the deadline, with nothing delivered, it is missing its delivery, although the execution itself still reads SUCCESS. Full run: 9 PASS, 0 FAIL, 2 LIMITATION.

## Architecture

```mermaid
flowchart TD
  IN[/"three read-only JSON files<br/>schedule, executions, deliveries"/] --> READ[strict reader<br/>ordinary files only, bounded, closed schemas]
  ASOF[/"evaluation instant<br/>--as-of, supplied by the caller"/] --> READ
  READ -- refused --> ERR[one error object<br/>exit 2, no report]
  READ --> DEDUP[identity check<br/>exact repeats noted, conflicting bodies quarantined]
  DEDUP --> ATTR[attribution<br/>record to window, unknown windows reported]
  ATTR --> TABLE[decision table<br/>first applicable rule wins]
  TABLE --> REPORT[report<br/>windows, findings, coverage, summary]
  REPORT --> OUT[/"JSON or Markdown on stdout<br/>exit 0, 1 or 3"/]
```

Source: [`architecture/components.mmd`](architecture/components.mmd).

## How a window is decided

Each window gets exactly one status. The rules are tried in this order and the first one that applies wins:

| Order | Status | When |
| --- | --- | --- |
| 1 | CONFLICT | The evidence contradicts itself: a record from the future, an execution started outside its window, a delivery that does not match its execution, a delivery before its execution ended, two executions for one window, or one identifier carrying two different bodies. |
| 2 | UNKNOWN | Evidence is older than the window allows, or a stream's coverage does not reach the interval the decision needs. |
| 3 | FAILED | The one valid execution ended with FAILED. |
| 4 | INCOMPLETE | The one valid execution is still RUNNING after the window closed. |
| 5 | PENDING | The window is still open, or a successful execution is still inside its delivery deadline. |
| 6 | MISSED | The window closed and no execution was recorded. |
| 7 | MISSING_DELIVERY | A successful execution has no delivery after its deadline. |
| 8 | LATE | The delivery came later than the allowed latency or after the deadline. |
| 9 | HEALTHY | None of the above. |

A conflict is never resolved by picking a winner, and stale or uncovered evidence never counts toward HEALTHY. Findings are separate from the status: a healthy window can still report an exact duplicate record. The full contract is in [`docs/decision-table.md`](docs/decision-table.md) and [`docs/contract.md`](docs/contract.md).

## Usage

```
python3 -m liveness_lab audit --schedule schedule.json --executions executions.json \
    --deliveries deliveries.json --as-of 2031-03-07T23:51:00Z [--format json|markdown]
```

| Exit | Meaning |
| --- | --- |
| 0 | Every window is HEALTHY or PENDING and there are no findings. |
| 1 | The evaluation reached a decision and it is not clean. |
| 2 | Input or configuration was refused. One error object is printed and no report. |
| 3 | At least one window is UNKNOWN, or the schedule holds no windows at all. |

## Testing

```
python3 -I -m unittest discover -s tests -v
python3 tests/privacy_scan.py
python3 tests/credential_gate.py && python3 tests/credential_gate.py --unfiltered
```

The test oracle was frozen before the implementation existed. Results and counts are in [`docs/test-coverage.md`](docs/test-coverage.md), and the defects found while building are in [`docs/review-history.md`](docs/review-history.md). What the lab does not do is in [`docs/known-limitations.md`](docs/known-limitations.md).

## Authorship

The author set the direction and scope and made the review decisions. The specification, the implementation and the tests were produced with AI assistance.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
