# Known limitations

- The lab reads recorded synthetic evidence at an instant the caller supplies. It does not observe a running system, poll anything or keep history between runs.
- A finding is reported and nothing else happens. There is no retry, no alert, no repair and no write to any input.
- Clock skew is not modeled. A record observed one second after `as_of` is future evidence, with no tolerance setting.
- Each window expects one execution and each successful execution one delivery. Retries, batches and partial deliveries are out of scope. A second execution or delivery is a conflict.
- Coverage is the caller's assertion that a stream is complete for an interval. The lab cannot check that assertion. A stream that claims coverage it does not have produces a wrong verdict, not a finding.
- Freshness is measured against `as_of`. Evaluating old windows at a much later instant makes their evidence stale on purpose, and those windows become UNKNOWN rather than inheriting health from old observations.
- `O_NOFOLLOW` refuses a symbolic link only as the last component of a path. A link in a parent directory is followed. The lab assumes the caller chooses its own input paths.
- The lab runs on Linux and POSIX only. It relies on `O_NOFOLLOW` and `O_NONBLOCK` when opening inputs.
- Memory use is bounded by the input limits, not small: three 2 MiB documents and a report of up to 16 MiB are held in memory.
