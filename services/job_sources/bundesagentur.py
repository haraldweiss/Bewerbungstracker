# SPDX-License-Identifier: AGPL-3.0-or-later
# © 2026 Harald Weiss
"""Bundesagentur Jobsuche-API (offiziell, kostenlos).

Doku: https://jobsuche.api.bund.dev/

## API-Stand (2026-08-04)

Der Listing-Endpoint wurde von `/pc/v4/jobs` auf `/pc/v6/jobs` gehoben (v4 →
404, siehe Admin: "HTTPError: 404 Client Error ... v4/jobs"). Detail-Endpoint
`/pc/v4/jobdetails/{base64(refnr)}` gilt weiterhin. Schema-Umbenennungen:

- Response-Key: `stellenangebote` -> `ergebnisliste`
- `refnr` -> `referenznummer`, `titel` -> `stellenangebotsTitel`, `beruf` -> `hauptberuf`
- `arbeitgeber` -> `firma`, `externeUrl` -> `externeURL`
- `arbeitsort{plz,ort,region}` -> `stellenlokationen[].adresse`
- `aktuelleVeroeffentlichungsdatum` -> `datumErsteVeroeffentlichung`
- `arbeitszeit`-Filterwerte: `vollzeit` -> `vz`, `teilzeit` -> `tz`, … (siehe
  `ARBEITSZEIT_CODES`); Semikolon-separierte Mehrfachwerte möglich (`vz;tz`).
- `umkreis` funktioniert unverändert (filtert nach Entfernung, Feld `entfernung`).

## Detail-Fetch-Strategie

Das Listing-Endpoint `/v6/jobs` liefert NUR Header-Metadaten (stellenangebotsTitel,
stellenlokationen, referenznummer) — KEINE Beschreibung. Der Pre-Filter wäre ohne
Description quasi blind (nur Titel-Match).

Lösung: Detail-Endpoint `/v4/jobdetails/<base64-refnr>` pro Job nachladen.
Bei 50 Jobs sequenziell ~50s — sprengt das Cron-Tick-Time-Budget. Daher
**parallel via ThreadPoolExecutor** (10 concurrent), bringt Total auf ~5s.

Bei timeout/Fehler einzelner Detail-Calls: Job wird trotzdem mit
`description=None` zurückgegeben, fällt durch Pre-Filter — kein Hard-Fail.
"""
from __future__ import annotations

import base64
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import requests

from services.job_sources.base import JobSourceAdapter, FetchedJob

logger = logging.getLogger(__name__)


URL_LISTING = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
URL_DETAILS = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobdetails"
HEADERS = {"X-API-Key": "jobboerse-jobsuche"}

# Transiente Netzwerk-/Upstream-Fehler: die API hat wiederholt mit
# ReadTimeout/ConnectionReset/5xx geantwortet. Ohne Retry zählt jeder
# einzelne Aussetzer als Fehlschlag und deaktiviert die Quelle nach 5×.
_LISTING_TIMEOUT_SECONDS = 30
_RETRY_BACKOFF_SECONDS = [2, 5]  # 3 Versuche total: 1×sofort + 2 retries


def _get_listing(url: str, params: dict, headers: dict) -> requests.Response:
    """GET Listing mit Retry+Backoff für transiente Fehler (Timeout,
    ConnectionError, 429, 5xx). 4xx (außer 429) werden sofort geraises."""
    last_exc = None
    for attempt, sleep_before in enumerate([0] + _RETRY_BACKOFF_SECONDS, start=1):
        if sleep_before:
            time.sleep(sleep_before)
        try:
            r = requests.get(
                url, params=params, headers=headers,
                timeout=_LISTING_TIMEOUT_SECONDS,
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_exc = exc
            logger.warning(
                "Bundesagentur request failed (Versuch %d/3): %s: %s",
                attempt, type(exc).__name__, exc,
            )
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last_exc = requests.HTTPError(
                f"{r.status_code} Server Error", response=r,
            )
            logger.warning(
                "Bundesagentur HTTP %d (Versuch %d/3)",
                r.status_code, attempt,
            )
            continue
        r.raise_for_status()
        return r
    raise last_exc if last_exc else RuntimeError("Bundesagentur: kein Response")

ARBEITSZEIT_CODES = {
    # v6-Kennungen (offiziell, siehe openapi.yaml): semikolon-separierbar.
    "vz": "vz", "tz": "tz", "snw": "snw", "ho": "ho", "mj": "mj",
    # Legacy-Formen (v4/passthrough) -> v6-Code.
    "vollzeit": "vz", "teilzeit": "tz", "schichtnachtwochenende": "snw",
    "schicht": "snw", "remote": "ho", "homeoffice": "ho", "heim": "ho",
    "minijob": "mj", "minijobber": "mj",
}


def _translate_arbeitszeit(value: str) -> str:
    """Übersetzt einen `arbeitszeit`-Config-Wert in v6-Kennungen. Mehrfachwerte
    werden semikolon-separiert ("vollzeit;teilzeit" -> "vz;tz"). Unbekannte
    Codes werden unangetastet durchgereicht (robust gegen künftige Enums).
    """
    parts = [p.strip() for p in str(value).split(";") if p.strip()]
    codes = []
    for p in parts:
        key = p.strip().lower()
        codes.append(ARBEITSZEIT_CODES.get(key, p.strip()))
    return ";".join(codes)


def _fetch_detail(refnr: str, session: requests.Session) -> dict | None:
    """Holt das Detail-Dokument für eine refnr. Returns None bei Fehler."""
    try:
        encoded = base64.b64encode(refnr.encode("utf-8")).decode("ascii")
        r = session.get(f"{URL_DETAILS}/{encoded}", headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def _employment_tags(detail: dict) -> list[str]:
    """Extrahiert die Anstellungs-Eigenschaften aus den arbeitszeit*-Flags
    + vertragsdauer für den Pre-Filter / Frontend-Anzeige.
    """
    tags = []
    if detail.get("arbeitszeitVollzeit"):
        tags.append("vollzeit")
    if any(detail.get(k) for k in (
        "arbeitszeitTeilzeitVormittag", "arbeitszeitTeilzeitNachmittag",
        "arbeitszeitTeilzeitFlexibel", "arbeitszeitTeilzeitAbend",
    )):
        tags.append("teilzeit")
    if detail.get("arbeitszeitSchichtNachtWochenende"):
        tags.append("schicht")
    if detail.get("istGeringfuegigeBeschaeftigung"):
        tags.append("minijob")

    vd = (detail.get("vertragsdauer") or "").upper()
    if vd == "UNBEFRISTET":
        tags.append("unbefristet")
    elif vd == "BEFRISTET":
        tags.append("befristet")
    return tags


def _location_from_listing(item: dict) -> str:
    """Ort aus dem Listing extrahieren. v6 liefert `stellenlokationen`
    (Liste von {adresse:{plz,ort,region}}), anders als das alte `arbeitsort`.
    """
    locs = item.get("stellenlokationen") or []
    parts = []
    for loc in locs:
        adr = loc.get("adresse") or {}
        piece = ", ".join(filter(None, [adr.get("plz"), adr.get("ort"), adr.get("region")]))
        if piece:
            parts.append(piece)
    if parts:
        return " | ".join(parts)
    ort = item.get("arbeitsort") or {}
    return ", ".join(filter(None, [ort.get("plz"), ort.get("ort"), ort.get("region")]))


def _location_from_detail(detail: dict, fallback_listing: dict) -> str:
    """Bei mehreren Standorten alle joinen — wichtig fürs Region-Matching
    (Pre-Filter sucht nach PLZ-Präfixen im Location-String).
    """
    locs = detail.get("stellenlokationen") or []
    if locs:
        parts = []
        for loc in locs:
            adr = loc.get("adresse") or {}
            piece = ", ".join(filter(None, [adr.get("plz"), adr.get("ort"), adr.get("region")]))
            if piece:
                parts.append(piece)
        if parts:
            return " | ".join(parts)
    # Fallback: Ort aus dem Listing (v6: stellenlokationen)
    return _location_from_listing(fallback_listing)


class BundesagenturAdapter(JobSourceAdapter):
    """Config:
        {"was":"Frontend","wo":"10115","umkreis":25,"arbeitszeit":"vollzeit"}

    Optional:
        {"max_details": 30}  — wenn Detail-Fetch zu langsam, weniger Jobs
                              voll-anreichern (Default: alle bis Listing-Limit).
    """
    URL = URL_LISTING
    HEADERS = HEADERS
    DETAIL_PARALLELISM = 10
    DEFAULT_MAX_DETAILS = 50

    def fetch(self) -> list[FetchedJob]:
        params = {
            "was": self.config.get("was", ""),
            "wo": self.config.get("wo", ""),
            "umkreis": self.config.get("umkreis", 25),
            "size": 50,
        }
        if self.config.get("arbeitszeit"):
            params["arbeitszeit"] = _translate_arbeitszeit(self.config["arbeitszeit"])

        r = _get_listing(self.URL, params, self.HEADERS)
        # v6 liefert die Resultate unter `ergebnisliste` (war `stellenangebote`).
        listing = r.json().get("ergebnisliste") or []

        max_details = int(self.config.get("max_details", self.DEFAULT_MAX_DETAILS))
        listing_to_enrich = listing[:max_details]

        # Parallele Detail-Fetches via Threading. requests.Session reuses
        # die TCP-Verbindung über Calls hinweg — nochmal ~30% Speed-Up.
        details_by_refnr = {}
        if listing_to_enrich:
            with requests.Session() as session, \
                 ThreadPoolExecutor(max_workers=self.DETAIL_PARALLELISM) as executor:
                future_to_ref = {
                    executor.submit(_fetch_detail, item["referenznummer"], session): item["referenznummer"]
                    for item in listing_to_enrich
                }
                for future in as_completed(future_to_ref):
                    refnr = future_to_ref[future]
                    detail = future.result()
                    if detail:
                        details_by_refnr[refnr] = detail

        jobs = []
        for item in listing_to_enrich:
            refnr = item["referenznummer"]
            detail = details_by_refnr.get(refnr)

            posted = None
            date_str = item.get("datumErsteVeroeffentlichung")
            if date_str:
                try:
                    posted = datetime.fromisoformat(date_str)
                except Exception:
                    pass

            external_url = item.get("externeURL") or \
                f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{refnr}"

            if detail:
                title = (
                    detail.get("stellenangebotsTitel")
                    or item.get("stellenangebotsTitel")
                    or item.get("hauptberuf", "")
                )
                description = detail.get("stellenangebotsBeschreibung")
                location = _location_from_detail(detail, item)
                # Anstellungsart-Tags ans Ende der Description hängen, damit
                # der Pre-Filter sie als Tokens findet ("vollzeit", "remote"
                # etc.) und Claude sie im Prompt sieht.
                tags = _employment_tags(detail)
                if tags:
                    description = (description or "") + "\n\n[Anstellungsart: " + ", ".join(tags) + "]"
                raw = {**item, "_detail": detail}
            else:
                title = item.get("stellenangebotsTitel") or item.get("hauptberuf", "")
                description = None
                location = _location_from_listing(item)
                raw = item

            jobs.append(FetchedJob(
                external_id=refnr,
                title=title,
                url=external_url,
                company=item.get("firma") or item.get("arbeitgeber"),
                location=location,
                description=description,
                posted_at=posted,
                raw=raw,
            ))
        return jobs
