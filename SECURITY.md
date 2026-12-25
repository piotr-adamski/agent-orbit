# Security policy

Security reports are accepted for `main` and the latest tagged release.
This is desktop monitoring software; no remediation deadline or security
certification is promised.

## Private reporting

Use [GitHub Private Vulnerability Reporting](https://github.com/piotr-adamski/agent-orbit/security/advisories/new).
If unavailable, contact the maintainer at
[piotr.adamski@brillnet-app.com](mailto:piotr.adamski@brillnet-app.com)
with subject `[agent-orbit security]`.

Include the commit/version, distribution, GNOME Shell and Python versions,
reproduction steps using synthetic data, impact, and any proposed fix. Do not
post vulnerabilities in public issues or pull requests. Never include real
tokens, `quotas.json` history, local session JSONL logs, or account identifiers.

## Relevant security boundaries

- Subprocess execution of local CLI tools (`codex`, `claude`, `agy`, `tmux`).
- Isolated `tmux` safe-mode session used to read the built-in Claude `/usage` screen.
- Local token counter scanning (reads numeric usage fields only; no prompt or response text).
- Session D-Bus `StatusNotifierItem` and `DBusMenu` interfaces.
- Local state directory (`0700`) and files (`0600`) under `$XDG_STATE_HOME/agent-orbit`.

See [docs/privacy.md](docs/privacy.md) for current guarantees and limitations.
