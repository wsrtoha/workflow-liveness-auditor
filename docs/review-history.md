# Review history

Defects are listed in the order they were found. Each one has a regression test that fails on the code before the fix.

## Found by the author while building v0.1.0

**O-019, a frozen oracle row that could not be reached.** The oracle was frozen before the implementation existed. On the first run, 43 of its 44 rows passed. Row O-019 expected a conflict from one execution identifier carrying two different bodies, but its second variant was observed before it ended, which the schema refuses. The row could only ever produce exit 2. The expectation was right and the fixture was wrong. The frozen file was not edited: the corrected row is in `tests/oracle/liveness-oracle-v0.1.0-errata.json` with its reason.

**D-1, a quarantined record turned a conflict into a clean absence.** The corrected O-019 then exposed a real defect. When one identifier carried two bodies, the first implementation quarantined both and dropped them from evaluation entirely. The window they had claimed was left with no execution and read as MISSED. The decision table forbids exactly that: an excluded record may not turn a window healthy or missed. A quarantined record is now withheld from evaluation while the window it claimed keeps the conflict. Regression: `QuarantineKeepsTheConflict` in `tests/test_contract.py`. On the code before the fix both of its tests fail, reporting MISSED where CONFLICT is required.

**D-2, a named pipe stopped the command before any check could run.** The first implementation opened each input with `O_RDONLY | O_NOFOLLOW` and then confirmed through the descriptor that it was an ordinary file. A named pipe with no writer blocks inside the open call itself, so the type check never ran and the command hung. Each input is now opened with `O_NONBLOCK` as well. A pipe, a device, a directory or a link is refused with `INPUT_PATH` and exit 2. Regression: `test_named_pipe_is_refused_without_blocking`. On the code before the fix it does not fail quickly. It times out after 20 seconds.

**D-3, the contract and the parser disagreed on repeated arguments.** The contract says no argument may repeat. The parser accepted a repeated `--format` and kept the last value. The parser now refuses it. Regression: `test_repeated_format_is_refused`.

**One header field removed from the published oracle.** The frozen oracle carried one header key that pointed outside this repository and meant nothing to its readers. The published oracle is the frozen file with that key removed and nothing else changed. All 44 cases are identical, and `derived_from` in the errata file records the frozen digest and the removed key.

**Two defects in the tests themselves.** A probe read files without closing them, which raised ResourceWarning. A check meant to show that the working directory does not change the report ran the command from a directory where the package could not be imported, so it compared real output with empty output and could not have passed for the right reason. Both were fixed before any result was recorded.

## Review of v0.1.0 by a second AI provider

The reviewer reproduced the archive, the tree and the frozen oracle derivation, then probed the code directly and returned five findings. All five were confirmed against the specification. Twenty regression cases are recorded in `tests/oracle/regressions-v0.1.1.json`. Fifteen fail on v0.1.0 and the other five are kept as controls.

**R10-1, the report left out what the contract requires.** There was no top-level coverage object, not even for an empty schedule, no split between global findings and findings about scheduled windows, no explicit count on findings, and the Markdown report dropped per-stream coverage and finding details. All of these are now present, in both formats.

**R10-2, identifiers were not typed by stream.** Quarantine and exclusion used the bare identifier, so a conflicting execution named `id-shared` also removed an unrelated delivery with the same identifier and turned a healthy window into MISSING_DELIVERY. Every exclusion key now carries the record kind.

**R10-3, freshness hid structural contradictions.** Stale deliveries were skipped before multiplicity and correlation were counted, so two stale deliveries with no execution read as UNKNOWN instead of a conflict. Multiplicity and correlation are now counted on every attributable record before any record is chosen. A fresh delivery for a stale execution is no longer called a mismatch, because the execution it names exists.

**R10-4, findings about unknown windows were not normalized.** Conflicting or duplicated records claiming an unknown window carried that window's keys, missed UNKNOWN_WINDOW, and the same conflict could be reported twice. They now carry null keys, UNKNOWN_WINDOW is reported once per identifier, the duplicate diagnostic survives next to a conflict, and identical findings are merged with a count.

**R10-5, coverage was required where the decision did not need it and hidden where it did.** A failed or absent execution was held UNKNOWN for missing delivery coverage, and incomplete coverage was not reported under a conflict. Delivery coverage is now needed only for a valid success, and INSUFFICIENT_COVERAGE is reported whatever the status. A running execution after the window needs execution coverage to the window end, the same interval as an absent or failed one.

**One more v0.1.0 defect, found by the rework.** With two executions in one window, a delivery that correctly named one of them was reported as CORRELATION_MISMATCH, because no single execution had been chosen. The conflict was the two executions, not the delivery. The demonstration `two-runs-one-window` keeps its CONFLICT status and loses that false finding, and its committed result was regenerated.

## Review of v0.1.1 by a second AI provider

**R10-3, residual.** Quarantine still ran before multiplicity was counted. With one execution identifier carrying two bodies and a second identifier beside it, the window was a conflict but MULTIPLE_EXECUTIONS was missing. With the same pattern on deliveries, one delivery was still picked and a latency reported. Multiplicity now counts every schema-valid identity that claims the window, quarantined or not, and no record is picked while a second identity exists. Three regression cases are recorded in `tests/oracle/regressions-v0.1.2.json`. Two fail on v0.1.1. The third checks that a quarantined identity counts only in the window it claims, and passes on both.
