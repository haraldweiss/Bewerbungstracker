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

## Runtime and maintenance state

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
