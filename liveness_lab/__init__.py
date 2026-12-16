"""Offline synthetic laboratory for workflow liveness auditing.

The laboratory shows one thing: an execution that reports success does not
establish that the work it was supposed to deliver arrived. It reads three
read-only JSON files, evaluates them against an explicit instant supplied by
the caller, and prints one report. It never reads the clock, opens a socket,
runs another program or writes to its inputs.
"""

__version__ = "0.1.2"
