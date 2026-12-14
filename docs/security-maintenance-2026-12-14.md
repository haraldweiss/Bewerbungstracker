# Verified dependency maintenance — 14 December 2026

Reviewed all current Dependabot proposals as part of the 11-repository audit.
GitHub has no open security alerts for this repository.

| Change | Merged source |
|---|---|
| SQLAlchemy 2.1.10, [#124](https://github.com/haraldweiss/Bewerbungstracker/pull/124) | `e5161e4`, already merged by native maintenance |
| Development JavaScript Anthropic SDK 1.20.0, [#123](https://github.com/haraldweiss/Bewerbungstracker/pull/123) | `0cb9b15`, already merged by native maintenance |
| Python Anthropic 2.20.0, [#125](https://github.com/haraldweiss/Bewerbungstracker/pull/125) | `095e0c5`, stable client/message/usage consumers independently reviewed |
| iCalendar 7.3.3, [#122](https://github.com/haraldweiss/Bewerbungstracker/pull/122) | `51588d4`, documentation-only upstream release; existing ICS interfaces retained |

Exact-head checks passed for both reviewed PRs and for combined source
`51588d49bb709f9bce11b069047fd172a39dad06`: Python, JavaScript Node 22/24,
Docker build/crypto/boot and secret checks. A fresh Python 3.12 environment
with both proposed versions passed **917 tests, one skip, one expected failure**.
Tests used mocks, not real provider or email credentials. An initial sandboxed
run failed 13 tests because public fixture hostnames could not resolve; the
network-enabled rerun passed without changes to the code or SSRF guard.

Neither new package belongs to the existing separate `requirements-prod.txt`;
the active Docker build and CI use `requirements.txt`. SQLAlchemy already
appears in both manifests and was updated in both by #124.

The automatic version-message classifier holds the `>=` requirement proposals
for review. It remains unchanged. The operator rollout pins the reviewed
revision and reuses the native deployment profile's official merged provenance,
CI, recipe hashes, crypto/backend gates, isolated canaries and runtime checks.
Its shared lock spans checks, backup, build, recreation and state save. Private
SQLite backup-API snapshots, environment/state and inspections are retained;
rollback uses the prior image, never a database restore. Five mocked recovery
and success scenarios pass; generic and Python reviewers approved the wrapper.

## Native deployment evidence

All five roles run source `51588d49bb709f9bce11b069047fd172a39dad06` on immutable
image `sha256:edc2cdde9f4f33ec5cdc2902abf87b4b389649ff098b93c3478b94eef7775672`,
tag `localhost/bewerbungen:daily-51588d49bb709f9bce11b069047fd172a39dad06`.
Each is running with zero restarts and reports Anthropic 2.20.0, iCalendar
7.3.3, SQLAlchemy 2.1.10, cryptography 51.0.1 and static OpenSSL 3.5.9.
Native crypto/canary checks and live pip check pass. Environment digest and
runtime contracts match their predecessors; SQLite quick_check is ok and WAL
is preserved. Public app HTTPS and the existing provider consumer credentials
return 200; a synthetic invalid login returns 401.

Private evidence on Oracle:
`/var/lib/wolfini-daily-apps/manual-review-51588d49bb709f9bce11b069047fd172a39dad06/`
(backups, receipt, verification.json), matching `attempts/<sha>/` (source and
build/canary/setup log), and `/root/provider-dependabot-20261214/manual-deploy.py`
(reviewed wrapper). Prior image retained under
`localhost/bewerbungen:before-manual-51588d49bb709f9bce11b069047fd172a39dad06`.
Use the pinned setup script with that IMAGE_TAG for rollback; do not restore
the databases for this dependency-only change. The transaction cleared its
pending marker and recorded the live source. After merging this Markdown-only
record, back up state, adopt its exact reviewed revision and save check-only
output. Documentation does not require another application rebuild.

Cross-repository findings:
[wolfini_de_web review](https://github.com/haraldweiss/wolfini_de_web/blob/main/docs/security-review-2026-12-14.md).
