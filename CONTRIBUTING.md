# Contributing to Orbit

Read [docs/architecture.md](docs/architecture.md), [docs/forecasting.md](docs/forecasting.md),
[docs/privacy.md](docs/privacy.md), [docs/testing.md](docs/testing.md),
and [docs/installation.md](docs/installation.md) before changing behavior.
Keep public documentation, code comments, and issue reports in English. Small,
focused pull requests are welcome.

Use issues for reproducible bugs and feature proposals. Report security
vulnerabilities privately through [SECURITY.md](SECURITY.md). Follow the
[Code of Conduct](CODE_OF_CONDUCT.md). Always use synthetic quota fixtures; never
attach real `quotas.json`, CLI session logs, tokens, or account identifiers.

## Development

Install the native dependencies listed in [docs/installation.md](docs/installation.md),
then run from the repository root:

```bash
bash scripts/validate.sh
```

Validation runs shell syntax checks, bytecode compilation, unit tests, and an
offscreen Cairo render check across both English and Polish locales. It does not
start the desktop service or call signed-in CLIs.

## Pull requests and licensing

Fork the repo, create a branch, explain the user-visible change, and include the
checks you ran. Keep local-only guarantees intact (no credential exports, no
telemetry, no conversation text stored). Avoid adding new dependencies or
background services without a clear need.

Contributions use Apache-2.0 on an inbound-equals-outbound basis; no CLA is used.
Every commit must certify the [DCO 1.1](DCO.md) with your own real name and an
authorized email (a GitHub noreply address is fine):

```bash
git commit -s
```

Never sign off on behalf of another contributor. CI runs with read-only
permissions and no account credentials. Maintainer releases follow
[docs/releasing.md](docs/releasing.md).
