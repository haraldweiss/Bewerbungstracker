# AGENTS.md — Bewerbungstracker

Shared instructions for all AI coding agents working in this repo. Both `CLAUDE.md` and `AGENTS.md` point here.

---

## 0. Before your first commit in a session

```bash
git config user.email   # must be: harald.weiss@wolfinisoftware.de
git config user.name    # must be: Harald Weiss
git fetch origin
```

If `user.email` is unset, empty, or fake — **stop, fix it, then proceed**. Past incident: 3 commits got pushed with **completely empty author and committer** (invisible on GitHub) because the local git config had `user.email=""`.

---

## 1. What this project is

- **Privacy-first application/job-application tracker** with email integration, PDF export, CV comparison
- Python Flask backend + IMAP/POP3/Gmail/Outlook integration + async task queue
- Deployed on Oracle VM (Docker, see `deploy/container/setup-oracle-vm.sh`)
- **Default branch: `master`** (not `main`)
- Remote: `github.com:haraldweiss/Bewerbungstracker`
- **GitHub ruleset active**: `15663686` protects only the default branch (`~DEFAULT_BRANCH`, currently `master`) against deletion and force-push (`non_fast_forward`). Non-default branches, including Dependabot branches, are outside this ruleset. Preserve the default-only scope and existing administrator bypass; do not disable protection for dependency maintenance.

---

## 2. Agent routing

### opencode (Throughput)
- `api/` → `services/` extraction-style refactors (recent pattern in `816cd7c`)
- Test-mock-path cleanup after refactor
- README / doc updates
- Blacklist/keyword tuning in `services/job_sources/`

### Claude Code (Care)
- IMAP / OAuth-token handling (`services/email_*`, `services/calendar_*`)
- Anthropic-client cost-tracking changes (`services/cost_tracker.py`)
- Production deploys to Oracle VM (docker, gunicorn, supervisor)
- DB schema migrations
- CV file upload paths (security-sensitive)

### Routing fallback when Care is unavailable
- Routing is a risk signal, not an absolute refusal rule. If Claude Code/Care is unavailable and the user explicitly asks to continue, opencode (or another throughput agent) may handle a Care-routed task **only with narrow scope and extra discipline**.
- Required fallback discipline: state that the task is normally Care-routed, keep changes minimal, follow the documented runbook/script exactly, avoid ad-hoc production edits, commit before deploy, deploy via `deploy/container/build.sh` + `deploy/container/setup-oracle-vm.sh`, verify with concrete commands, and document the outcome in `CHANGELOG.md`.
- If the task touches secrets, raw email/CV contents, DB migrations, or irreversible production data changes and the safe path is unclear, stop and ask for explicit user confirmation before proceeding.

---

## 3. Hard rules

### 3.1 Architecture invariant — `services/` is source of truth
- Business logic lives in `services/*.py`. `api/*.py` is **thin** routing only.
- After the 2026-05-27 refactor: `api/jobs_cron.py` and `api/jobs_user.py` shrank by ~920 lines because the logic moved to `services/job_matching/claude_utils.py` and `services/email_import_utils.py`.
- **Don't re-fatten `api/`**. If you find logic there, either it pre-dates the refactor (move it to `services/`) or this rule needs revisiting (discuss).

### 3.2 Anthropic client deduplication
- `_get_anthropic_client()` in `services/job_matching/claude_utils.py` is the **single source of truth**.
- Don't instantiate `anthropic.Anthropic(...)` directly anywhere else — go through the helper so cost tracking + retry + auth stay consistent.

### 3.3 Email parsing safety
- `services/email_import_utils.py` strips signatures/footers before keyword matching. The heyjobs blacklist had false-positives from email footers — fix `5390a77` hardened this. **Don't bypass the footer-strip** when adding new email-source parsers.

### 3.4 Privacy
- No telemetry, no external tracking, no analytics. Everything is local-or-on-the-user's-server.
- CV file uploads + email bodies + applications are sensitive. Don't log raw content; redact in logs.

### 3.4.1 Browser assets — all vendored (no CDN)
- **All browser JS libraries are vendored locally** in `components/vendor/`: `jspdf.umd.min.js`, `jspdf.plugin.autotable.min.js`, `pdf.min.js`, `pdf.worker.min.js`, `mammoth.browser.min.js`. No CDN dependencies for JS.
- The CSP in `app.py` no longer lists any external CDN in `script-src` or `worker-src`. The only `worker-src` entry is `'self' blob:` (for the vendored pdf.worker).
- **When adding a new browser library**, vendor it in `components/vendor/`, reference it via `/components/vendor/...` in `index.html`, and update CSP if it needs special permissions (img-src, worker-src, etc.).
- **When changing CSP**, verify `tests/test_security_headers.py` still passes.
- **Avoid adding new CDN dependencies** — always vendor first. If a CDN source is unavoidable (e.g., a library too large to vendor), update CSP + document in the commit + update this section.
- **Known regression class:** 2026-07-03 (twice). First, CSP was too strict and blocked CDN sources. Second, the Service Worker cached CDN responses with wrong MIME type (`text/html`), causing all external scripts to be refused — even after CSP was fixed. The vendor approach eliminates both failure modes.
- **Service Worker interaction:** The SW (`service-worker.js`) intercepts all `GET` requests including cross-origin ones matching static asset extensions (`.js`, `.css`, etc.). Vendored assets bypass the CDN layer entirely and avoid MIME-type mismatches from cached responses.

### 3.5 Async task queue
- Long-running work goes through `services/tasks/handlers/`. Don't block the Flask request thread for >1s.
- Cron tasks defined in `services/tasks/handlers/cron_*.py`.
- **Der WORKER-Container MUSS dieselbe `.env` mounten wie die APP** (`-v /etc/bewerbungen/bewerbungen.env:/app/.env:ro`) — der Entrypoint sourct `/app/.env` für alle Rollen. Ohne sie fehlt dem Worker `DATABASE_URL`, er fällt auf den **relativen** Default `sqlite:///bewerbungstracker.db` (= `/app/bewerbungstracker.db`, leer) zurück und pollt eine ANDERE DB als die App → enqueued Tasks bleiben stumm `queued`, der Worker sieht sie nie. Gleiche Failure-Klasse wie der Volume-Split 2026-06-12 (§7), nur via Env statt Volume. Schnelldiagnose: `docker exec -i bewerbungen-worker python -` mit `from app import create_app; create_app().config['SQLALCHEMY_DATABASE_URI']` → muss `sqlite:////app/data/bewerbungstracker.db` zeigen (4 Slashes, absolut), nicht den relativen Default.

### 3.6 `/loop` für Polling / wiederkehrende Tasks (Claude Code)
- Wenn eine Aufgabe Polling, periodische Status-Checks oder wiederholtes Ausführen desselben Prompts / Slash-Commands erfordert, **`/loop` nutzen** statt sequenzieller Sleep-Schleifen oder manuellem Wiederausführen.
- Typische Fälle: Deploy-Status auf VPS überwachen, Cron-Run abwarten, `/babysit-prs`-artige Routinen, „prüfe alle 5 Minuten ob X fertig ist".
- Faustregel: ab **2 Wiederholungen mit Zeit-/Intervall-Komponente** ist `/loop` vorteilhaft. Für reine Hintergrund-Tasks, bei denen das System Claude ohnehin per Notification weckt (`run_in_background`), KEIN `/loop` — das ist Polling-Verschwendung.
- Nicht für einmalige Tasks. Nicht als Ersatz für `/schedule` / scheduled-tasks (das ist für längere/cron-artige Routinen außerhalb der laufenden Session).
- **opencode**: Stand 2026-06-05 ist kein direktes `/loop`-Äquivalent bekannt. Falls eine opencode-Session Polling braucht → Frage an User stellen oder die Polling-Aufgabe an Claude Code abgeben. Wenn ein opencode-Pendant auftaucht, hier ergänzen.

### 3.7 Session-Limit-Handoff bei ~90 % (Pflicht, gilt allgemein)
**Sobald Anzeichen vorliegen, dass die Session ~90 % des Context-/Token-Limits erreicht hat — VOR weiteren Aktionen Übergabe schreiben und stoppen.**

Anzeichen (eines reicht): wiederholte System-Compression-Hinweise; sehr viele/große Tool-Outputs in der laufenden Session; lange ununterbrochene Arbeit mit mehreren Subagent-Dispatches; Auto-Compression-Trigger feuert demnächst.

**Übergabe = neuer datierter Eintrag in §7 (Handoff zone)** mit mindestens:
- Was fertig wurde in dieser Session: Commits (SHA), Branches, PRs (Link).
- Was lokal noch nicht committed / nicht gepusht ist (Pfad + Kurzbeschreibung).
- Was als nächstes ansteht und WO exakt weitergemacht werden kann (Datei + Zeile, oder Task-Nummer im Plan).
- Bei Subagent-Driven-Development aktiv: zuletzt abgeschlossener Task, nächster auszuführender Task, offene Reviewer-Issues.

**Nach der Übergabe:**
- KEINE weiteren Subagents dispatchen.
- KEINE Pushes / PR-Updates / Merges / Deploys.
- Eine knappe Schluss-Nachricht: „Session bei ~90 %, Übergabe in §7 geschrieben, hier ist Schluss."

**Faustregel:** Im Zweifel zu früh übergeben statt zu spät. Eine zu früh geschriebene Übergabe kostet wenig; eine bei einem Subagent-Push abgebrochene Session kostet richtig (verlorener Kontext + halbe Reviews + möglicherweise inkonsistente Commit-Reihenfolge).

### 3.8 Keine persistenten Hotfixes in laufenden Containern (Pflicht)
**Änderungen an Produktions-Containern NIE per `sed`/`docker cp`/`docker exec`-Edit „dauerhaft" lassen.** Solche Hotfixes überleben keinen Image-Neubau und erzeugen stille **Drift** zwischen „was läuft" und „was im Repo/Image ist" — genau das hat die Session 2026-06-12 gekostet (opencode-Hotfixes nur im Container, dazu zwei latente master-Bugs `f6c2b28`/cron-Env, die erst beim Rebuild zuschlugen).

Erlaubt ist ein Hotfix **nur** zum sofortigen Service-Retten in einem Incident — und dann gilt **in derselben Session**:
1. Fix in den Repo committen (Code **oder** `deploy/container/*`), PR auf.
2. Image neu bauen (`deploy/container/build.sh` → SHA-Tag) und Container über `setup-oracle-vm.sh` neu erstellen, damit Laufendes == Committed.
3. Im Handoff (§7) festhalten, falls der Repo-Teil noch offen ist.

**Deploy-Disziplin:** Container immer über `setup-oracle-vm.sh` erzeugen (single source of truth für Volume-Namen/Env/Ports), nie per ad-hoc `docker run` aus dem Gedächtnis. Image immer mit `build.sh` bauen (taggt SHA + `:latest`) → Rollback via `IMAGE_TAG=<sha> setup-oracle-vm.sh rebuild`. Vor Merge müssen die CI-Gates grün sein (`.github/workflows/ci.yml`: pytest **und** Image-Build+Boot+Healthcheck — letzteres fängt die Bind-/Boot-Klasse, die Unit-Tests nicht sehen).

### 3.9 ai-provider-service Token bei Rebuild erhalten (Pflicht)

Ein normaler Image-Rebuild rotiert den `SERVICE_TOKEN` nicht, wenn die bestehende
Env-Datei und ihre Werte erhalten bleiben. Beim verifizierten Rebuild am
2026-12-01 waren vollständige Env, `SERVICE_TOKEN` und Env-Datei-Hash vor/nach
Recreate identisch; ein Token-Sync oder Bewerbung-Neustart war nicht nötig.

- `SECRET_KEY`, `SERVICE_TOKEN` und Verbraucher-Konfigurationen nicht als
  Nebenwirkung eines Dependency-Rebuilds neu erzeugen oder ändern.
- Werte nur in geschützten Vergleichen prüfen; niemals `docker inspect`-Env oder
  Token-Werte in Chat/Logs ausgeben. Öffentliche Health-Prüfung und unveränderte
  Runtime-Konfiguration getrennt vom authentifizierten Verbrauchertest belegen.
- Bei einer ausdrücklich beauftragten Rotation müssen alle Verbraucher
  koordiniert aktualisiert und anschließend authentifiziert geprüft werden.
  `401: Missing or invalid Bearer token` bleibt ein möglicher Hinweis auf einen
  veralteten Verbraucher, ist aber keine erwartete Folge jedes Image-Neubaus.

---

### 3.10 Dependabot-Alerts — regelmäßige Prüfung (monatlich)

**Ziel:** Sicherheitslücken in Dependencies zeitnah erkennen und beheben, bevor sie ausgenutzt werden.

**Workflow (monatlich oder bei Benachrichtigung):**

1. **Alle Repos prüfen:**
   ```bash
   # GitHub API: Liste aller Repos
   gh repo list haraldweiss --json name --limit 30
   
   # Für jedes Repo: offene Alerts abrufen
   gh api repos/haraldweiss/<repo>/dependabot/alerts --jq '.[] | select(.state == "open")'
   ```

2. **Priorisierung:**
   - **HIGH/CRITICAL:** Sofort beheben (innerhalb 48h)
   - **MEDIUM:** Innerhalb 1 Woche beheben
   - **LOW:** Beim nächsten regulären Update berücksichtigen

3. **Behebungsstrategie:**
   - **Python (requirements.txt):** `pip install <package>==<patched-version>`, dann `pip freeze > requirements-prod.txt`
   - **Node.js (package.json):** `npm audit fix` (oder `--force` bei Breaking Changes)
   - **Transitive Dependencies:** `npm audit fix` aktualisiert automatisch
   - **Nicht anwendbare Vulnerabilities:** Dokumentieren (z.B. "betrifft nur SSR, App nutzt nur Client-Side React")

4. **Verifikation:**
   - Tests laufen lassen (`pytest` / `npm test`)
   - Bei Production-Code: Deploy + Smoke-Test
   - Commit mit klarer Message: `security(deps): fix <vulnerability> via <method>`

5. **Dokumentation:**
   - CHANGELOG.md: Neuer Eintrag mit behobenen Alerts
   - Bei mehreren Repos: Cross-Repo-Zusammenfassung

**Bisherige Fixes:**
- 2026-08-04: Bewerbungstracker (cryptography 50.0.0, brace-expansion 1.1.18)
- 2026-08-04: mail-client (react-router-dom 7.18.2, RSC-Vuln nicht anwendbar)
- 2026-08-04: knopfkiste (postcss, brace-expansion via npm audit fix)
- 2026-08-04: Claude-KI-Usage-Tracker (5x undici via npm audit fix)

---

### Dependency maintenance caveats (2026-10-27)

- Use Python 3.11+ for the current development dependencies (validated on 3.12).
- bcrypt 5 is in place with a SHA-256 pre-hash and a legacy-login path — see hard rule §3.12; never bypass `AuthService`.
- npm dependency PRs require JavaScript test verification in addition to Python/Docker CI. `npm test` is the gate (frontend/app suites via jsdom, currently 32 tests); `npm run test:legacy` runs the retired Claude-era `lib/` suites separately. Never re-enable `lib/__tests__` in the default config to "fix" a red run — those 43 stale assertions predate this rule and are documented in CHANGELOG 2026-10-27. The coordinated Babel 8 toolchain uses explicit `@babel/core`, both presets 8.1.5+, and `babel-jest` 30.5.2+. Keep the scoped `babel-preset-current-node-syntax` core override until its upstream Babel 7-only dependency tree is repaired; never force all nested Jest Babel cores to v8 or disable the Jest preset (mock hoisting). Development Node must satisfy `^22.18.0 || >=24.11.0`, with npm 11.19.1+ (npm 10 retains stale peer warnings). CI runs a clean npm install, `npm ls @babel/core`, and all JavaScript/toolchain tests.

### 3.11 Application mutations and document exports

- Validate application JSON in `services/application_service.py` before changing ORM fields. Required company/position must be non-empty strings; optional text accepts strings/null; status must be an existing `ApplicationStatus`; dates must parse as ISO. Preserve the existing German and English status values.
- Company/position duplicate checks must be user-scoped, exclude the edited record, and apply the same database normalization to both operands. Check conflicts before restoring trash entries; keep them in trash on HTTP 409.
- ReportLab `Paragraph` accepts markup. Escape every plain-text input, including applicant names, addresses, job titles, body and signature; only then turn preserved newlines into controlled `<br/>`. DOCX must preserve the same explicit HTML line breaks.

### 3.12 Passwort-Hashing: immer über `AuthService` (SHA-256 + bcrypt)

- **Nie `bcrypt.hashpw`/`checkpw` direkt aufrufen.** Seit bcrypt 5 wirft alles über **72 UTF-8-Bytes** `ValueError` (bcrypt 4 hat still abgeschnitten). `AuthService.hash_password()` hasht deshalb `SHA-256 → base64 → bcrypt`; der 44-Byte-ASCII-Digest macht die Länge irrelevant und enthält garantiert kein NUL-Byte (bcrypt stoppt am ersten NUL und würde einen rohen 32-Byte-Digest still schwächen — deshalb base64).
- **Speicherformat:** `$bcrypt-sha256$<bcrypt-hash>`. Der Prefix ist die Migrationsmarkierung; `AuthService.is_legacy_hash()` erkennt Altbestände (`$2b$…` ohne Prefix).
- **Legacy-Login bleibt möglich:** `verify_password()` prüft alte Hashes gegen die **auf 72 Bytes abgeschnittene** Eingabe — genau das Verhalten von bcrypt 4, damit bestehende Nutzer sich nicht aussperren. `login_user()` re-hasht dabei transparent in das neue Format (einmalig, best-effort; ein Fehler dort darf den Login nie verhindern).
- **Kein eigenes Vergleichen:** nie `password_hash == hash_password(...)`, nie Hashes loggen. `verify_password()` fängt `ValueError` (kaputter Hash, zu lange Eingabe) und liefert `False` statt 500.
- **Passwortlänge nicht künstlich begrenzen** — durch den Pre-Hash sind lange Passphrasen erlaubt; eine 200-Zeichen-Passphrase ist gewollt.
- **Nicht rückbauen:** ein Downgrade auf bcrypt 4 würde das neue Format unbrauchbar machen (der Prefix-Hash wäre nicht verifizierbar). `requirements.txt`/`requirements-prod.txt` bleiben auf **bcrypt 5.1.0**.
- Verifiziert 2026-10-27: `pytest tests/` → **915 passed, 1 skipped, 1 xfailed**; 7 neue Auth-Tests (lange Passphrase, Legacy kurz/lang, Einmal-Upgrade, malformed Hash).

---

## 4. Verification standards

```
Verified: pytest tests/ (NNN passed), services/ refactor smoke-tested
locally, NOT deployed yet
```
or
```
Verified: pytest tests/api/test_jobs_user.py (12/12 passed), did not test
the email cron path (requires real IMAP)
```

For changes that touch IMAP / email cron / Anthropic API: state explicitly whether you tested with real credentials or mocks only.

---

## 5. Commit style

- Granular: 3–8 small commits per topic
- Concrete numbers ("796 lines extracted from api/ to services/")
- Bug reproducer in body
- Polish pass as separate commit
- Default branch is `master` — PR base is `master`, not `main`

---

## 5.1 Sync discipline — git, AGENTS.md, README must stay current

Cross-project rule (canonical statement in `wolfini_de_web` AGENTS.md §5.1). Every non-trivial change in this repo must update three artifacts in lockstep:

1. **Git** — commit the change. Don't end a session with uncommitted operational work in the tree. If a session can't commit (blocked hook, etc.), say so in the handoff entry (§7).
2. **AGENTS.md** — update whenever the change adds/modifies/invalidates a hard rule (§3), a deploy/verify procedure (§4-§6), or a follow-up the next session needs (§7). Includes *removing* stale entries in the same commit they go obsolete.
3. **README** — update when the change affects setup, env vars, ports, ownership/permission expectations, deploy steps, or known caveats. Create one if missing AND the change warrants it.

If a sibling repo is touched in the same session (`wolfini_de_web`, `ai-provider-service`, `Claude-KI-Usage-Tracker`), the same three artifacts must be updated *there too* — link the sibling PR from the handoff entry.

---

## 6. Quick reference

| What | Path / command |
|---|---|
| Run dev | `python app.py` (or per `DEPLOYMENT.md`) |
| Tests | `pytest tests/` |
| Production deploy | see `deploy/container/setup-oracle-vm.sh` |
| Container build | see `deploy/container/build.sh` |
| Services layer | `services/` — business logic |
| API layer | `api/` — thin routing only |
| Admin API | `api/admin.py` — Status-Übersicht, Health-Checks |
| Calendar API | `api/calendar.py` — Interview-Erkennung + Kalender-Ansicht |
| Calendar parser | `services/calendar_parser.py` — Datum-/Zeit-Extraktion aus Freitext |
| Async tasks | `services/tasks/handlers/` |
| Anthropic client | `services/job_matching/claude_utils.py::_get_anthropic_client` |
| Email parsing | `services/email_import_utils.py` |
| Cost tracking | `services/cost_tracker.py` |
| Cron handlers | `services/tasks/handlers/cron_*.py` |
| Backup-Service | `services/backup_service.py` — Auto-Backups auf Bewerbungs-Mutationen |
| Datei-Backups | `scripts/backup_db.py` im Cron-Container (täglich 03:00 UTC) → `/app/data/backups/` |

### 6.1 Backups (Stand 2026-08-04)

- **App-Versionen (`backup_history`):** feuern bei Bewerbungs-Mutationen (CRUD) und brauchen den
  DEK. Beim Login wird der DEK serverseitig mit `ENCRYPTION_KEY` gesiegelt
  (`users.server_encrypted_dek`); `BackupService._get_dek()` fällt darauf zurück. **Nach jedem
  Deploy/Neustart einmal neu einloggen**, damit die Siegelung (re-)gesetzt wird — sonst stille
  Backup-Lücken bis zum Login.
- **Datei-DR (`backup_db.py`):** benötigt `DB_PATHS` + `BACKUP_DIR` in der `.env` (Default-Pfade
  gelten nur für die Native-Installation unter `/var/www/bewerbungen`). Cron-Container mountet das
  `bewerbungen_data`-Volume (siehe `setup-oracle-vm.sh start_cron`).
- **`GUNICORN_WORKERS=2`** (Prod-Env): Mit `server_encrypted_dek` (server-wrapped DEK) funktioniert das Backup-System auch mit Multi-Worker zuverlässig. Der DEK wird beim ersten Login persistent in der DB gespeichert und in den prozesslokalen Cache geladen. 2 Worker gewährleisten, dass die Site bei hängenden AI-Calls erreichbar bleibt (Fix 2026-08-04).

---


## 7. Handoff zone

### 2026-11-04 — Development dependency security follow-up

- Scoped `glob@>=9` to `^14.0.3` and `minimatch@>=9` to `^11.0.4`, covering Jest/test-exclude without changing application dependencies. This fixes the glob cancellation and minimatch amplification advisories (GHSA-3g3m-2fjr-6pw4 / GHSA-g3hv-75wg-m249).
- Verified clean install, all 31 JavaScript tests, npm 10.9.4 lockfile validation and independent dependency review. Full npm audit now has zero moderate/high/critical findings; five propagated low findings remain from unpatched `deepmerge@4.3.1` in Jest. Production audit has zero findings. Do not force npm's proposed Jest downgrade.
- Uses the current Node 22/24 development toolchain; no Python/runtime change or production deployment is required.


Session-Protokolle und Übergaben sind in [`CHANGELOG.md`](./CHANGELOG.md) dokumentiert.

Neue Handoffs bitte dort eintragen, nicht in AGENTS.md.

---

<!-- Append notes here with date and agent type. Use CHANGELOG.md for new entries. -->

### 2026-10-27 — bcrypt 5 nach Produktion deployt (oracle-vm), Legacy-Login bewiesen

- **Anlass:** User-Freigabe („can you deploy?"). Deployt wurde Merge `3a9dd23` (PR #71, bcrypt 5 + SHA-256-Pre-Hash).
- **Ablauf wie dokumentiert:** `git archive` des Merge-Commits → `/home/opc/bewerbungstracker-release-3a9dd23` → `deploy/container/build.sh 3a9dd23` → `IMAGE_TAG=3a9dd23 deploy/container/setup-oracle-vm.sh rebuild`. Alle 5 Container laufen auf dem neuen Tag (app/worker/cron/email-service/imap-proxy), `RestartCount=0`.
- **Vorher:** SQLite-Snapshot via Backup-API im Container → `/app/data/backups/pre-bcrypt5-20261027T125356Z.db` (82 MB, `integrity_check=ok`).
- **Image-Beweis (vor dem Swap geprüft, nicht danach geraten):** `bcrypt 5.0.0` im Image, `bcrypt.hashpw(b"x"*100, gensalt())` → `ValueError`, `auth_service.py` enthält den `$bcrypt-sha256$`-Marker. Das `ValueError` ist genau der Grund für den Pre-Hash — der Check gehört künftig in jedes bcrypt-Bump-Verfahren.
- **E2E gegen die echte API** (`POST https://bewerbungen.wolfinisoftware.de/api/auth/login`): Legacy-`$2b$`-Hash → **200** und der Hash wurde **in der DB in-place** auf `$bcrypt-sha256$` migriert; falsches Passwort → 401; 260-Byte-Passphrase → 200; deren 52-Zeichen-Präfix → **401** (kein stilles Truncaten mehr).
- **Live-Daten unberührt:** 4 echte User behalten ihren `$2b$`-Hash und migrieren beim nächsten Login. Zwei temporäre `deploycheck-*@example.invalid`-User wurden nach dem Test wieder entfernt (Users wieder 4).
- **Nachlauf:** Site 200, DB `integrity_check=ok` + `journal_mode=wal`, keine Tracebacks in app/worker/cron, Worker hat 2 Task-Worker gespawnt, Cron liest `/app/deploy/container/crontab`.
- **Rollback:** `IMAGE_TAG=da3010a deploy/container/setup-oracle-vm.sh rebuild` (Image liegt lokal; `:latest` zeigt auf `3a9dd23`). Ein Rollback ist unkritisch: Hashes aus dem neuen Schema werden von bcrypt 4 schlicht nicht verifiziert — betroffen wären nur User, die sich **nach** dem Deploy eingeloggt haben (derzeit keiner außer den gelöschten Test-Usern).
- **Merkregel:** Produktions-DB vor Auth-Änderungen immer per `sqlite3.backup()` (nicht `cp`) sichern — `cp` einer WAL-Datenbank ist kein konsistenter Stand.

### 2026-11-03 — Blockierte Dependabot-Majors belegt geschlossen

- #98 (ESLint 10) und #48 (@eslint/js 10) geschlossen: `eslint-plugin-react@7.37.5` deklariert `eslint ^3 … ^9.7`; `Frontend (vitest)` scheiterte nach ~6 s in `npm ci`, nicht in den Tests.
- #91 (TypeScript 7, Backend) geschlossen: `ts-jest@29.4.15` peer `typescript >=4.3 <7`.
- #71 (Babel 8, Backend) geschlossen: `@babel/preset-env@8.0.7` verlangt `@babel/core ^8`, der Jest-Transform läuft über `babel-jest@30` auf Babel 7.
- #59 (TypeScript 7, Server-Scraper) geschlossen: `typescript@7.0.2` exportiert `createSourceFile`, `ScriptTarget` und `forEachChild` nicht mehr (gegen das veröffentlichte Paket geprüft), die `src/browser-evaluation.test.ts` nutzt. Der grüne CI-Lauf auf diesem PR ist älter als der Test.
- Unverändert: Backend TypeScript 5.9.3, Frontend ESLint 9.39.5 + @eslint/js 9.x, Babel 7. Jede dieser Aktualisierungen nur zusammen mit ihrer koordinierten Migration wieder öffnen.

### Coding-agent credential safety (2026-11-09)

Local Claude permission rules and saved agent transcripts may contain literal
credentials. Keep them outside Git; shared `.claude/settings.json` must use
variable references rather than secrets. `Secret safety` CI rejects tracked local
agent state and scans introduced commits with Gitleaks, including documentation,
example files, and password-bearing commands. Existing history was audited
separately; this CI job is not a claim that historical credentials are safe.
If a credential was committed, revoke or rotate it before considering the leak
resolved. Do not print secret values in scan logs, reviews, or handoffs.

Related secret-safety CI changes: [wolfini_de_web](https://github.com/haraldweiss/wolfini_de_web/pull/258), [Claude-KI-Usage-Tracker](https://github.com/haraldweiss/Claude-KI-Usage-Tracker/pull/101), [ai-provider-service](https://github.com/haraldweiss/ai-provider-service/pull/55), [Bewerbungstracker](https://github.com/haraldweiss/Bewerbungstracker/pull/94).

### 2026-11-16 — Dependency deployment and native daily profile

- Source b7a3b99b deployed on native Oracle ARM64 through the committed build/setup scripts. All five roles running; Gunicorn27.0.1 / Anthropic2.8.0 verified, public200, config hash/shared data preserved. Previous image retained as localhost/bewerbungen:pre-dependabot-20261116.
- Owner approved the root-owned native daily dependency job at06:40Europe/Berlin, coordinated in wolfini_de_web scripts/maintenance/daily_apps.py. Only official compatible bot manifest histories with exact-head CI, pinned build/setup, isolated canaries and unchanged runtime contract deploy. Failed attempts remain pending for manual inspection; never restore a production DB automatically. See that repository's docs/daily-dependabot-maintenance.md.


### Container crypto build preservation (2026-11-23)

The Dockerfile builds the pinned cryptography 51.0.1 / static OpenSSL 3.5.9 wheel
in a disposable native builder. Preserve its pip constraint, source SHA checks,
final package/backend verification and `pip check`; the stock 51.0.1 wheel has
OpenSSL 4.1.1. A cryptography bump requires coordinated source/hash/gate review.
Run `python3 security/cryptography/smoke-image.py <sha-tagged-image>` after the
normal build helper and before container recreation. Preserve the runtime image
contract, all data mounts and existing Compose image-selection overrides until
explicitly switching them to the verified release. Full procedure:
[security/cryptography/README.md](security/cryptography/README.md).

### 2026-12-02 — Prepared dependency security follow-up

See `docs/security-maintenance-2026-12-02.md` for exact candidate versions,
validation, regeneration decisions and any upstream compatibility hold.

### 2026-12-07 — Dependency rollout completed

Source 5dcef3c is deployed on all five Oracle roles after native build, isolated
canary and live runtime checks. Daily profile pins the reviewed new Dockerfile;
state is adopted only after confirming the deployed image and preserved runtime.
See docs/security-maintenance-2026-12-07.md for exact image, rollback, SQLite
backup, verification and sibling frontend rollout. Markdown-only maintenance
followups do not need another image build when runtime inputs remain identical.

### 2026-12-14 — Reviewed Anthropic/iCalendar updates deployed

- Independently reviewed #125 (Anthropic 2.20.0) and #122 (iCalendar 7.3.3),
  merged as `095e0c5`/`51588d4`. Includes native #124 SQLAlchemy 2.1.10 and
  #123 development JavaScript SDK 1.20.0. Exact-head and combined CI pass;
  fresh Python 3.12: 917 passed, one skipped, one expected failure (mocks only).
- Existing `>=` classifier remains conservative. Reviewed operator wrapper
  reused all native profile gates, with shared lock, private consistent backups
  and verified image rollback; generic/Python review and five recovery scenarios
  pass. No installed policy/configuration changes.
- Source `51588d49bb709f9bce11b069047fd172a39dad06` is live in all five roles,
  image `sha256:edc2cdde9f4f33ec5cdc2902abf87b4b389649ff098b93c3478b94eef7775672`.
  Runtime/env preserved, zero restarts; package versions and cryptography
  51.0.1/static OpenSSL 3.5.9 verified. Pip check, SQLite integrity/WAL and
  provider consumer authentication pass; app200/invalid-login401.
- Backups, receipt, verification and rollback references:
  `docs/security-maintenance-2026-12-14.md`. No pending marker. All 11 repos had
  zero security alerts and zero open PRs after dependency merges. Cross-repo
  report: `wolfini_de_web/docs/security-review-2026-12-14.md`.
  After this Markdown-only merge, preserve state, adopt its exact reviewed head,
  then save check-only output; do not rebuild the app for the documentation.
