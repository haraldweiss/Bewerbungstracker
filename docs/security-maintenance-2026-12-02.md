# Prepared security maintenance — 2 December 2026

Update the scoped minimatch floor to ^11.0.10 and its locked matcher helper to
1.1.0; update locked ws to 8.23.1. All affected packages are development/test
packages. No Python requirements, vendored browser library, service worker,
application source or runtime container dependency changes.

Validation: clean npm install, all 31 JavaScript tests pass, npm audit reports
zero vulnerabilities. No five-role production image rebuild is required for
these development-only changes.
