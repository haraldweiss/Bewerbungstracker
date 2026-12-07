# Dependency maintenance — 7 December 2026

The latest Spark Dependabot notices were reconciled with all 11 owned GitHub
repositories. The sole open security alert was tracker minimatch #185; PR #160
updated its nested development copy to 11.0.10 and GitHub now reports it fixed.
The older mail-client ws #41 and tracker cross-spawn #165 alerts were already
fixed, not dismissed. The other ten repositories had no open alerts.

Compatible Bewerbungstracker PRs #113 (bcrypt 5.1.0), #115 (ReportLab 5.1.3)
and #118 (Anthropic 2.17.0) were reviewed and merged. The separate Babel preset
PRs #114/#117 were closed because they omitted the coordinated core/transform
migration. Cryptography #116 was held as draft because its >=51 requirement
conflicted with the deliberate 50.0.2 source-wheel constraint.

## Resolved build blockers

PR #120 upgrades cryptography to 51.0.1 across source URL/hash, requirements,
constraint, builder and image smoke. Static OpenSSL 3.5.9 and its existing source
hash stay intact. The stock wheel is not substituted. Both whitespace Fernet
compatibility and MultiFernet generator rotation fail on 51.0.0, pass on 51.0.1,
and are now exercised by the crypto gates. The incompatible fixture is >=52.

Babel core and both presets move together to 8.1.5 with explicit babel-jest
30.5.2. The version-scoped current-node-syntax override handles unused Babel 7
syntax-plugin peers without forcing Jest's own nested Babel 7 consumers to 8.
The Jest preset stays enabled. Node must satisfy ^22.18.0 || >=24.11.0 and npm
11.19.1+; CI pins npm 11.19.1 and runs Node 22 and 24. A TypeScript/import test
rejects a transform that drops mock hoisting. Existing browser/application code
and stored data/key formats are unchanged.

## Verification

- Exact code head cc98afae2ac04d21e7dbb1b49a92131def7d7aef: GitHub CI run
  47753303968 passed Python, both JavaScript matrix jobs and x86 Docker smoke.
- Local Python: 917 passed, 1 skipped, 1 expected failure; 12 crypto gates pass.
- Clean npm 11.19.1 install, valid core tree, 32 tests and coverage instrumentation
  pass. Full npm audit reports zero findings.
- Native Oracle ARM64 candidate localhost/bewerbungen:candidate-cc98afa is
  sha256:a1135606734df134aeb8b4e77724e1a6aabaeb1abd8613c30a7afd013b946839.
  Offline smoke verifies cryptography 51.0.1, OpenSSL 3.5.9, dependency consistency,
  image contract and both negative gates. All 12 gates pass inside this image.
- Existing native isolated canary passes app HTTP 200, worker/email/IMAP startup
  and native supercronic version, with synthetic keys, no network and an empty
  disposable volume. Protected logs: /root/dependabot-build-20261207-cc98afa/.
- Independent crypto and TypeScript/build reviews found no blockers. No real
  Anthropic request or IMAP authentication was exercised; API tests use mocks.
- Sibling tracker f6882eb passes CI and a fresh frontend production build.
  Its minimatch update is development-only; no serving runtime package changed.

## Initial build-only state

This work prepares and verifies the build. Serving containers were not recreated.
Bewerbung production still uses image
sha256:1c4b2bf07d4da72668b52d1cedfc1496c3e2ca2c920196eac3b984c68b074a9c,
with zero restarts and public HTTPS 200 during validation. Its pre-existing
OpenSSL legacy-provider warning is also present in the new candidate; modern
crypto and backwards-compatible Fernet checks pass in both build environments.

The native daily maintenance report remains REVIEW REQUIRED for the source
changes. Its reviewed baselines were deliberately retained: a built candidate
is not deployed source. For a later rollout, follow deploy/container/build.sh
and setup-oracle-vm.sh, preserve all existing env/data/identity/ports/overrides,
verify every role and the public endpoint, then back up maintenance state and
adopt only the actually verified merged revision as described in the sibling
wolfini_de_web docs/daily-dependabot-maintenance.md. Do not clear the review by
adopting a source revision that is not serving.

## Verified production rollout — 7 December 2026

The owner subsequently authorized rollout and required rebuilds. Exact merged
source `5dcef3c57c6c16afb003857b95512769e646389c` was fetched on Oracle, rebuilt
through the committed native build helper and passed offline image/crypto gates.
The reviewed root-owned daily deployer ran its isolated canary and recreated
all five roles through the unchanged pinned setup script. Serving image:
`sha256:ca25b7cf9db4d0543e2ba392357ab4d2f4de579e9fe1ff3908869d01bcec667b`,
tag `localhost/bewerbungen:daily-5dcef3c57c6c16afb003857b95512769e646389c`.

All five roles run that image with zero restarts. Full environment fingerprints,
env-file hash, mounts, commands, entrypoints, identity, network, ports, resource
limits, security settings, logging and ulimits match the pre-rollout snapshot.
Seven deployed file hashes match the merged source. Public HTTPS returns 200;
a synthetic nonexistent login returns 401. Live versions: cryptography 51.0.1,
OpenSSL 3.5.9, bcrypt 5.1.0, Anthropic 2.17.0, ReportLab 5.1.3, Gunicorn 27.0.1,
SQLAlchemy 2.1.10. `pip check` and disposable-key crypto operations pass. Startup
logs contain no tracebacks or critical errors. The pre-existing legacy-provider
warning remains unchanged. No real IMAP authentication or paid AI request was
triggered by the rollout probes.

Before switching, SQLite's backup API created
`/app/data/backups/pre-dependabot-rollout-20261207.db` (95,014,912 bytes, mode0600,
integrity ok). Post-rollout database integrity is ok and journal mode is WAL.
No database restore or schema migration was performed. A disposable offline
native AuthService probe accepts a long Unicode passphrase and rejects wrong,
truncated and malformed inputs without mounting production data.

Rollback image: `localhost/bewerbungen:before-rollout-20261207`; the daily
runner also retained its `before-daily-<source>` tag. Private runtime/state/config
snapshots and deployment/verification logs are under
`/root/dependabot-rollout-20261207/` (directory0700; private evidence files0600). Rollback must use the
pinned setup script and retained image while preserving the existing data volume;
never automatically restore a database after the new image has served users.

The local daily profile now pins the reviewed Dockerfile SHA-256
`13fcd6f50b8f5b10402cf517ee1ef762073705d17f1183ddd27612b5631e141e`;
the setup hash remains `9023de7f8a43071e70ea53502b79e2cd80cafebd6907ae239e63f4e080ab9e98`.
The verified release baseline was adopted only after the live checks passed.
Documentation-only followup revisions require no image rebuild when their diff
contains only Markdown and deployed runtime/source fingerprints still match.

Sibling tracker source f6882eb was rebuilt with the pinned native Node24 adapter:
clean install, lint (0 errors/34 existing warnings), type-check, 126 tests and
production build passed. Its public entry and asset bytes match; entry SHA-256
`2162b6e12534783500cba339b90e75ab428585f0243577c7af1e32c838cf8d64`.
The frontend was published with a private previous-dist backup. Backend container
identity/image stayed unchanged and healthy. Its verified source baseline was
adopted. The other nine source baselines were already current and needed no rebuild.
