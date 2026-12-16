# Security

This is an offline reference lab on synthetic data. It has no network access, no accounts and no secrets, and it handles no real records.

Please report a problem through a private GitHub security advisory on this repository. Useful reports name the commit, the exact input files, the `--as-of` value and the observed result.

The command reads three input paths and nothing else. It opens each path without following a symbolic link and in non-blocking mode, confirms through the open descriptor that it is an ordinary file, and reads it within a fixed bound. A named pipe, a device, a directory or a link is refused before any byte is read. The command never writes a file, never reads the clock, never opens a socket and never starts another program. What it does not defend against is in [docs/known-limitations.md](docs/known-limitations.md).

The repository runs two scans in CI: a privacy scan (`tests/privacy_scan.py`) and a credential-scan gate (`tests/credential_gate.py`, detect-secrets with default filters and with all default filters disabled, each against a reviewed baseline). The privacy scan has no exemption list. It accepts only the exact reviewed lines in `tests/privacy_reviewed.json`, which here are the two canonical addresses inside the unmodified license text. Both scans check what they detect. They are not a claim of a complete secret or privacy audit.
