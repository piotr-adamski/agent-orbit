# Releasing Orbit

Releases are cut from `main` by the maintainer after CI and secret scanning pass.

## Checklist

1. Confirm all commits on `main` carry DCO sign-offs:
   ```bash
   git log --format='%h %s%n%b' main -n 10
   ```
2. Update the version string in `src/agent_orbit/providers.py` (`clientInfo`)
   and add the release entry with date to `CHANGELOG.md`.
3. Run the full local validation suite and secret scan:
   ```bash
   bash scripts/validate.sh
   gitleaks detect --source . --redact --verbose
   ```
4. If the UI or layout changed, regenerate `docs/preview.png` from synthetic
   data and inspect it visually before committing.
5. Commit with DCO sign-off (`git commit -s`), push to `origin main`, and wait
   for both GitHub Actions workflows (`CI` and `Secret scan`) to complete green.
6. Tag and publish the release:
   ```bash
   git tag -s vX.Y.Z -m "Orbit vX.Y.Z"
   git push origin vX.Y.Z
   gh release create vX.Y.Z --title "Orbit vX.Y.Z" --notes-file <notes>
   ```
