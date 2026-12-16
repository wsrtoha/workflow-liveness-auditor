# Decision table

## Validity

A record counts toward a window only when it passed the schema, is not an exact repeat that was already counted, is not quarantined for carrying two different bodies under one identifier, was not observed after `as_of`, is not older than the window's `max_evidence_age_s` at `as_of`, and names a workflow and window the schedule holds. An execution must also start inside `[start, end)`. A delivery must name the one valid SUCCESS execution of its window and must not precede that execution's end.

Identifiers are typed by stream: an execution and a delivery may share an identifier without affecting each other.

A record that fails these tests is never dropped quietly. It produces a finding, and the window it claimed is held as CONFLICT or UNKNOWN by the table below. A quarantined record is withheld from evaluation, but the window it claimed keeps the conflict.

## Statuses

The deadline of a window is its `end` plus `delivery_grace_s`. Latency is `delivered_at` minus the execution's `ended_at`. The first rule that applies wins.

1. CONFLICT: a record observed after `as_of`, an execution started outside its window, a delivery that names no execution of its window or names one that did not succeed, a delivery earlier than its execution's end, more than one distinct execution or more than one distinct delivery for the window, or a quarantined identifier claiming the window. Multiplicity and correlation are structural: they are counted on every attributable record, fresh or stale, before any record is chosen.
2. UNKNOWN: any evidence older than the threshold, or a coverage interval that does not reach the interval the decision needs.
3. FAILED: exactly one valid execution, and it ended FAILED.
4. INCOMPLETE: exactly one valid execution, still RUNNING, and `as_of` is at or after `end`. Before `end` the same window is PENDING.
5. PENDING: `as_of` is before `end`, or a valid SUCCESS execution exists and `as_of` is before the deadline.
6. MISSED: the window closed and no valid execution exists.
7. MISSING_DELIVERY: a valid SUCCESS execution, no valid delivery, and `as_of` is at or after the deadline.
8. LATE: latency is greater than `max_latency_s`, or the delivery came after the deadline.
9. HEALTHY: everything else.

Equality is inclusive in the direction that favors the evidence: latency equal to the maximum, delivery exactly at the deadline and age exactly at the threshold all pass. An execution that starts exactly at `end` is outside its window.

## Required coverage

A window that starts after `as_of` requires no coverage. Otherwise the execution stream must cover the interval from `start` to `min(as_of, deadline)` when one valid successful execution exists, and to `min(as_of, end)` otherwise, which covers an absent, failed or still running execution. The delivery stream is needed only when one valid successful execution exists, and then to `min(as_of, deadline)`. A stream that is not needed reports zero seconds, `applicable` false and a null ratio. When a counted record was observed after `end`, the interval for its stream extends to that observation. Incomplete coverage is reported as INSUFFICIENT_COVERAGE whatever the status, including under a conflict.

## Findings

DUPLICATE_RECORD, CONFLICTING_RECORD, FUTURE_EVIDENCE, STALE_EVIDENCE, UNKNOWN_WINDOW, OUTSIDE_WINDOW, ORPHAN_DELIVERY, CORRELATION_MISMATCH, MULTIPLE_EXECUTIONS, MULTIPLE_DELIVERIES, NEGATIVE_LATENCY, LATE_DELIVERY, EXECUTION_FAILED, EXECUTION_INCOMPLETE, MISSED_EXECUTION, MISSING_DELIVERY and INSUFFICIENT_COVERAGE.

Findings stand apart from the status. An exact duplicate is reported and leaves the status as it was. A failed execution is reported even when a mismatched delivery makes its window a conflict. A record for a window the schedule does not hold produces UNKNOWN_WINDOW, and a delivery also ORPHAN_DELIVERY, with null workflow and window ids. Duplicate and conflict findings about such a record carry null keys too. Identical findings are merged into one entry whose `count` says how many there were.
