# Test coverage

## What is tested

The suite has 38 test methods in six files.

- `tests/test_oracle.py` runs the frozen oracle: 44 literal cases written before the implementation existed, with one row superseded in the errata file. Together they reach all 9 statuses, all 17 finding codes and all four exit codes, including every equality boundary the decision table names. The harness checks both files against their recorded digests first, so a quiet edit to either fails the suite.
- `tests/test_contract.py` covers what a small literal row cannot. It feeds a named pipe, a symbolic link, a device, a directory and a missing path as input, and it reaches the record, window and file-size ceilings. It sends a byte order mark, invalid UTF-8 and arguments the command does not accept. It checks byte-identical output under permuted arrays and from another working directory, a report free of paths and host names, inputs left unchanged after a run and after the process is killed, the two report formats agreeing, and the 16 MiB report bound.
- `tests/test_regressions.py` runs 23 regression cases from the probes of the two reviews by a second AI provider. Each case is checked against the whole report: the complete finding list, null keys and counts, the coverage blocks, Markdown parity and byte-identical output under reversed input order where it asks. Twenty came from the review of v0.1.0: fifteen of them fail on v0.1.0 and the other five pass and stay as controls. Three came from the review of v0.1.1: two fail on v0.1.1 and the third passes on both.
- `tests/test_demos.py` regenerates the demonstration results and compares them byte for byte with the committed copies.
- `tests/test_docs.py` checks that the published text agrees with the code and the results: the README diagram against its source, the README excerpt and totals against the committed summary, the method count in this file, every refusal and finding code in the contract and the decision table, and no web address outside the license.

## Author results on v0.1.2

These are the author's own runs on the tree extracted from the candidate archive. They are not the second AI provider's review.

| Run | Methods | Passed | Skipped | ResourceWarning |
| --- | --- | --- | --- | --- |
| CPython 3.11, as root | 38 | 38 | 0 | 0 |
| CPython 3.12, as root | 38 | 38 | 0 | 0 |
| CPython 3.13, as root | 38 | 38 | 0 | 0 |
| CPython 3.13, unprivileged user, no network | 38 | 38 | 0 | 0 |

No test is skipped in any run, so every test ran in every configuration.
