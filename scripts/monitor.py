#!/usr/bin/env python3
"""Monitor Epic's public free-games promotions feed during the pre-reveal window."""
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".cache/epic-state.json"
DATA = ROOT / "docs/data"
BASE = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
REGIONS = (("IN", "India"), ("US", "United States"))
MAX_HISTORY = 250
WINDOW_HOURS = 2


def now_dt():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def now():
    return iso(now_dt())


def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def next_free_promo_change(records, current_time):
    """Find the next start/end boundary for a free-game promotion in cached data."""
    candidates = []
    for rec in records:
        categories = rec.get("categories") or []
        title = (rec.get("title") or "").lower()
        is_giveaway = (
            "freegames/vaulted" in categories
            or any(word in title for word in ("mystery", "secret", "coming soon"))
        )
        for offer in rec.get("upcomingOffers") or []:
            start = parse_dt(offer.get("startDate"))
            if start and start > current_time and (is_giveaway or offer.get("discountPercentage") == 0):
                candidates.append(start)
        for offer in rec.get("currentOffers") or []:
            end = parse_dt(offer.get("endDate"))
            if end and end > current_time and (is_giveaway or offer.get("discountPercentage") == 0):
                candidates.append(end)
    return min(candidates) if candidates else None


def get_region(code, label):
    query = urlencode({"locale": "en-US", "country": code, "allowCountries": code})
    req = Request(BASE + "?" + query, headers={
        "User-Agent": "CassetteWatcher/1.0 (public promotions change monitor)",
        "Accept": "application/json",
    })
    with urlopen(req, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))

    elements = payload.get("data", {}).get("Catalog", {}).get("searchStore", {}).get("elements", [])
    if not isinstance(elements, list):
        raise ValueError("Unexpected Epic catalog response")

    records = []
    for item in elements:
        if not isinstance(item, dict):
            continue
        promos = item.get("promotions") or {}
        current = promos.get("promotionalOffers") or []
        upcoming = promos.get("upcomingPromotionalOffers") or []
        title = item.get("title") or item.get("name") or "Untitled catalog entry"
        if not current and not upcoming and not any(x in title.lower() for x in ("mystery", "secret", "coming soon")):
            continue

        def offers(groups):
            out = []
            for group in groups:
                for offer in group.get("promotionalOffers") or []:
                    setting = offer.get("discountSetting") or {}
                    out.append({
                        "startDate": offer.get("startDate"),
                        "endDate": offer.get("endDate"),
                        "discountPercentage": setting.get("discountPercentage"),
                    })
            return out

        mappings = item.get("offerMappings") or []
        slug = mappings[0].get("pageSlug") if mappings and isinstance(mappings[0], dict) else None
        images = [
            {"type": im.get("type"), "url": im.get("url")}
            for im in item.get("keyImages") or []
            if isinstance(im, dict) and im.get("url")
        ]
        categories = sorted({
            c.get("path") or c.get("name") or "" if isinstance(c, dict) else str(c)
            for c in item.get("categories") or []
        } - {""})
        records.append({
            "region": code,
            "regionName": label,
            "id": item.get("id"),
            "namespace": item.get("namespace"),
            "title": title,
            "description": item.get("description"),
            "offerType": item.get("offerType"),
            "pageSlug": slug,
            "storeUrl": f"https://store.epicgames.com/en-US/p/{slug}" if slug else None,
            "keyImages": images,
            "categories": categories,
            "currentOffers": offers(current),
            "upcomingOffers": offers(upcoming),
        })
    return records


def fingerprint(record):
    keys = ("title", "description", "offerType", "pageSlug", "keyImages",
            "categories", "currentOffers", "upcomingOffers")
    raw = json.dumps({k: record.get(k) for k in keys}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    scanned_dt = now_dt()
    scanned = iso(scanned_dt)
    latest_path = DATA / "latest.json"
    history_path = DATA / "history.json"
    status_path = DATA / "status.json"
    previous_latest = read(latest_path, {})
    history = read(history_path, [])
    old_state = read(STATE, {"fingerprints": {}, "firstSeenAt": {}})
    old_fps = old_state.get("fingerprints", {})
    first_seen = old_state.get("firstSeenAt", {})

    # Scheduled jobs wake every 15 minutes, but make no Epic requests until
    # two hours before the next known free-game promotion boundary.
    next_change = next_free_promo_change(previous_latest.get("records", []), scanned_dt)
    window_start = next_change - timedelta(hours=WINDOW_HOURS) if next_change else None
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    if event_name == "schedule" and window_start and scanned_dt < window_start:
        old_status = read(status_path, {})
        status = {
            "lastCheckedAt": old_status.get("lastCheckedAt"),
            "regionsChecked": old_status.get("regionsChecked", []),
            "errors": old_status.get("errors", []),
            "monitorInterval": "15 minutes; Epic feed requests only inside the 2-hour pre-promotion window",
            "monitoringState": "Waiting for the 2-hour window",
            "nextPromotionAt": iso(next_change),
            "windowStartsAt": iso(window_start),
            "nextCheckAt": iso(window_start),
        }
        if status != old_status:
            status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        print(f"Outside monitoring window. Next promotion: {iso(next_change)}; checks begin: {iso(window_start)}")
        return 0

    records, errors = [], []
    for code, label in REGIONS:
        try:
            records.extend(get_region(code, label))
        except Exception as exc:
            errors.append(f"{code}: {type(exc).__name__}: {exc}")

    if errors and not records:
        print("\n".join(errors), file=sys.stderr)
        return 1

    new_fps, new_first_seen, signals = {}, {}, []
    # Backfill existing entries from the earliest first-seen event this project recorded.
    historical_first = {}
    for event in history:
        if event.get("type") != "new_entry" or not event.get("productId"):
            continue
        key = f'{event.get("region")}:{event.get("productId")}'
        event_at = event.get("at")
        previous = historical_first.get(key)
        if event_at and (previous is None or event_at < previous):
            historical_first[key] = event_at

    for rec in records:
        identity = f'{rec["region"]}:{rec.get("namespace") or ""}:{rec.get("id") or rec["title"]}'
        fp = fingerprint(rec)
        new_fps[identity] = fp
        seen_key = f'{rec["region"]}:{rec.get("id") or rec["title"]}'
        first_at = first_seen.get(identity) or historical_first.get(seen_key) or scanned
        new_first_seen[identity] = first_at
        rec["firstDetectedAt"] = first_at

        previous = old_fps.get(identity)
        if previous is None:
            kind, message = "new_entry", f'New promoted catalog entry: {rec["title"]}'
        elif previous != fp:
            kind, message = "entry_changed", f'Public catalog data changed: {rec["title"]}'
        else:
            continue
        signals.append({
            "type": kind, "severity": "notice", "region": rec["region"],
            "title": rec["title"], "productId": rec.get("id"),
            "message": message, "storeUrl": rec.get("storeUrl"), "at": scanned,
        })

    region_map = {}
    for rec in records:
        key = rec.get("id") or rec["title"]
        region_map.setdefault(key, set()).add(rec["region"])
    for key, seen in region_map.items():
        if len(seen) == 1:
            rec = next(r for r in records if (r.get("id") or r["title"]) == key)
            signals.append({
                "type": "regional_difference", "severity": "info",
                "region": rec["region"], "title": rec["title"],
                "productId": rec.get("id"),
                "message": f'Entry currently appears only in {rec["regionName"]} feed',
                "storeUrl": rec.get("storeUrl"), "at": scanned,
            })

    if signals:
        history = (signals + history)[:MAX_HISTORY]
        history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    latest = {
        "scannedAt": scanned,
        "records": sorted(records, key=lambda r: (r["region"], r["title"].lower())),
        "signals": signals,
        "errors": errors,
        "source": BASE,
        "note": "First detected means first observed by Cassette Watcher, not Epic's internal creation timestamp. Public catalog monitoring only.",
    }
    comparable = lambda obj: {k: obj.get(k) for k in ("records", "signals", "errors")}
    if comparable(latest) != comparable(previous_latest) or not latest_path.exists():
        latest_path.write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if new_fps != old_fps or new_first_seen != first_seen or not STATE.exists():
        STATE.write_text(json.dumps({
            "fingerprints": new_fps,
            "firstSeenAt": new_first_seen,
            "updatedAt": scanned,
        }, indent=2) + "\n", encoding="utf-8")

    next_change = next_free_promo_change(records, scanned_dt)
    window_start = next_change - timedelta(hours=WINDOW_HOURS) if next_change else None
    status = {
        "lastCheckedAt": scanned,
        "regionsChecked": [code for code, _ in REGIONS if not any(e.startswith(code + ":") for e in errors)],
        "errors": errors,
        "monitorInterval": "15 minutes; Epic feed requests only inside the 2-hour pre-promotion window",
        "monitoringState": "Waiting for the 2-hour window" if window_start and scanned_dt < window_start else "Monitoring window active",
        "nextPromotionAt": iso(next_change) if next_change else None,
        "windowStartsAt": iso(window_start) if window_start else None,
        "nextCheckAt": iso(window_start) if window_start and scanned_dt < window_start else None,
    }
    old_status = read(status_path, {})
    if status != old_status or not status_path.exists():
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    print(f"Scanned {len(records)} promoted entries; {len(signals)} signals; {len(errors)} regional errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
