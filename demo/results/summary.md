# Demonstration results

9 PASS, 0 FAIL, 2 LIMITATION.

| scenario | result | exit | statuses |
| --- | --- | --- | --- |
| coverage-gap | PASS | 3 | w-0401 UNKNOWN |
| exact-duplicate | PASS | 1 | w-0701 HEALTHY |
| missing-after-deadline | PASS | 1 | w-0201 MISSING_DELIVERY |
| negative-latency | PASS | 1 | w-0601 CONFLICT |
| no-windows | PASS | 3 | no windows |
| outcomes-side-by-side | PASS | 1 | w-0101 HEALTHY, w-0102 MISSING_DELIVERY, w-0103 LATE, w-0104 MISSED, w-0105 FAILED, w-0106 INCOMPLETE, w-0107 PENDING |
| pending-before-deadline | PASS | 0 | w-0201 PENDING |
| stale-evidence | PASS | 3 | w-0301 UNKNOWN |
| two-runs-one-window | PASS | 1 | w-0501 CONFLICT |
| no-live-system | LIMITATION | - | The laboratory reads recorded synthetic evidence at an instant the caller supplies. It does not observe a running system and says nothing about one. |
| no-remediation | LIMITATION | - | A finding is reported and nothing else happens. There is no retry, no alert, no repair and no write to any input. |
