# Contract

## Command

`python3 -m liveness_lab audit --schedule PATH --executions PATH --deliveries PATH --as-of INSTANT [--format json|markdown]`

Every argument except `--format` is required, and none may repeat. Any other argument is refused. The default format is `json`.

## Timestamps

Every instant is spelled `YYYY-MM-DDTHH:MM:SSZ`: ASCII, whole seconds, UTC, year 2000 to 2099. An offset, a fractional part, a lowercase `z`, whitespace or a date that does not exist is refused, never repaired.

## Inputs

All three files are UTF-8 JSON objects without a byte order mark, at most 2 MiB each and nested at most 12 levels. Duplicate keys, unknown keys, NaN, infinities and a boolean where an integer belongs are refused. Identifiers match `^[a-z][a-z0-9_-]{0,63}$`.

The schedule holds `schema_version` (1), `windows` (at most 1000) and the two coverage intervals `execution_coverage` and `delivery_coverage`, each with `from` and `through`. A window holds `workflow_id`, `window_id`, `start`, `end`, `delivery_grace_s`, `max_latency_s` and `max_evidence_age_s`. A window is half-open, `[start, end)`, and lasts at most 86400 seconds. Windows of one workflow may not overlap. Grace and latency are 0 to 86400 seconds and latency may not exceed grace. Evidence age is 1 to 604800 seconds. Coverage must satisfy `from <= through <= as_of`.

Each stream holds `schema_version` (1) and `records` (at most 10000). An execution record holds `execution_id`, `workflow_id`, `window_id`, `started_at`, `ended_at`, `status` and `observed_at`. Its status is SUCCESS, FAILED or RUNNING. A RUNNING execution has `ended_at` null and a terminal one does not, and `started_at <= ended_at <= observed_at` holds. A delivery record holds `delivery_id`, `execution_id`, `workflow_id`, `window_id`, `delivered_at` and `observed_at`, with `delivered_at <= observed_at`.

A schedule with no windows is accepted only with both streams empty.

## Report

The JSON report holds `report_version`, `as_of`, `windows`, `findings`, `coverage` and `summary`, encoded with sorted keys and no insignificant whitespace, and is at most 16 MiB. Each window entry carries its status, its latency in seconds when a valid delivery exists, and its coverage per stream: whether the stream is needed, required and covered seconds, whether it is complete, and a ratio given as an integer numerator and denominator, or null when nothing was required. The top-level `coverage` sums the needed streams over all windows, with zero seconds and null ratios when nothing was needed. Every finding carries `count`. No floating point value appears. The summary carries the count of every status, the decided and deferred window counts, the windows that needed coverage and how many had it complete, the finding count split into findings about scheduled windows and global findings, the healthy share among decided windows as a numerator and denominator, and `reason`, which is `NO_WINDOWS` for an empty schedule and null otherwise. The Markdown report carries the same counts, coverage figures and finding details.

Findings are ordered by workflow, window, code, record kind (`delivery`, `execution`, `schedule`, `window`), record id and then their own canonical encoding. Findings about a window the schedule does not hold carry null workflow and window ids and sort first.

## Exit codes and refusals

| Exit | Meaning |
| --- | --- |
| 0 | Every window is HEALTHY or PENDING and there are no findings. |
| 1 | A decision was reached and it is not clean. |
| 2 | Refused. One object `{"error":{"code":...,"detail":...}}` is printed and no report. |
| 3 | At least one window is UNKNOWN, or `summary.reason` is `NO_WINDOWS`. |

Refusal codes: `INPUT_SCHEMA`, `INPUT_UNKNOWN_KEY`, `INPUT_DUPLICATE_KEY`, `INPUT_TYPE`, `INPUT_TIME_FORMAT`, `INPUT_ID_FORMAT`, `INPUT_DEPTH`, `INPUT_ENCODING`, `INPUT_PATH`, `INPUT_LIMIT`, `CONFIG_WINDOW_OVERLAP`, `CONFIG_WINDOW_BOUNDS`, `CONFIG_LATENCY_BOUNDS`, `CONFIG_COVERAGE` and `OUTPUT_LIMIT`. The detail is a fixed phrase. It never carries a path, a host name or a value read from the input.
