# Dependency build implementation plan

> Execute inline with independent review before integration.

Goal: resolve the cryptography and Babel upgrade blockers without weakening the native OpenSSL or application runtime contracts.

Design: pin cryptography 51.0.1 (including its upstream Fernet regression fixes), continue compiling against the SHA-256-pinned static OpenSSL 3.5.9, and move all requirement/constraint/verifier/smoke expectations together. Upgrade Babel only as a clean, supported Jest dependency combination. Existing application code, data/key formats, and deployment configuration stay intact.

1. Reproduce the existing crypto build failure and run baseline gates. Verify official source hashes and current Jest/Babel compatibility.
2. Add Fernet compatibility regression checks, run them against 51.0.0 to demonstrate failure, then update the native source recipe and all version gates to 51.0.1. Move the incompatible future fixture to >=52.
3. Clean-install the supported Babel 8/Jest combination, run JavaScript tests, and add JavaScript CI so future preset updates are covered.
4. Run all Python tests and crypto gates, JavaScript tests and audit, native ARM64 image build, offline runtime-contract/crypto smoke, and independent code review. Retain all production services while validating the candidate.
5. Update maintenance/build documentation and open a draft PR. Integrate only after exact-head CI and native verification pass. Record any rollout and maintenance-baseline status explicitly; do not adopt unverified deployed source.

Progress: crypto and Babel migrations implemented and independently reviewed.
Code head cc98afa passes full CI and native ARM64 image/isolated canary gates.
Final documentation commit records the source/artifact distinction; production
rollout and baseline adoption remain separate from this build request.
