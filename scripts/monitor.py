#!/usr/bin/env python3
"""Monitor only Epic's publicly accessible free-games promotions feed."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".cache/epic-state.json"
DATA = ROOT / "docs/data"
BASE = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
REGIONS = (("IN", "India"), ("US", "United States"))
MAX_HISTORY = 250


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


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
    scanned = now()
    records, errors = [], []
    for code, label in REGIONS:
        try:
            records.extend(get_region(code, label))
        except Exception as exc:
            errors.append(f"{code}: {type(exc).__name__}: {exc}")

    if errors and not records:
        print("\n".join(errors), file=sys.stderr)
        return 1

    old_state = read(STATE, {"fingerprints": {}})
    old_fps = old_state.get("fingerprints", {})
    new_fps, signals = {}, []
    for rec in records:
        identity = f'{rec["region"]}:{rec.get("namespace") or ""}:{rec.get("id") or rec["title"]}'
        fp = fingerprint(rec)
        new_fps[identity] = fp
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

    # Regional mismatches are useful signals, but not proof of a hidden title.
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

    latest_path = DATA / "latest.json"
    history_path = DATA / "history.json"
    status_path = DATA / "status.json"
    previous_latest = read(latest_path, {})
    history = read(history_path, [])
    if signals:
        history = (signals + history)[:MAX_HISTORY]
        history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    latest = {
        "scannedAt": scanned,
        "records": sorted(records, key=lambda r: (r["region"], r["title"].lower())),
        "signals": signals,
        "errors": errors,
        "source": BASE,
        "note": "Public catalog monitoring only. This cannot access private or unreleased Epic data.",
    }
    comparable = lambda obj: {k: obj.get(k) for k in ("records", "signals", "errors")}
    if comparable(latest) != comparable(previous_latest) or not latest_path.exists():
        latest_path.write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Save the baseline only when something actually changed, preventing empty commits every 5 minutes.
    if new_fps != old_fps or not STATE.exists():
        STATE.write_text(json.dumps({"fingerprints": new_fps, "updatedAt": scanned}, indent=2) + "\n", encoding="utf-8")

    old_status = read(status_path, {})
    status = {
        "lastCheckedAt": scanned,
        "regionsChecked": [code for code, _ in REGIONS if not any(e.startswith(code + ":") for e in errors)],
        "errors": errors,
        "monitorInterval": "5 minutes (GitHub Actions schedule; runs may be delayed)",
    }
    # Keep status commits to at most one every 30 minutes unless an error changes.
    write_status = old_status.get("errors") != errors or not status_path.exists()
    if not write_status and old_status.get("lastCheckedAt"):
        try:
            previous = datetime.fromisoformat(old_status["lastCheckedAt"].replace("Z", "+00:00"))
            write_status = (datetime.now(timezone.utc) - previous).total_seconds() >= 1800
        except ValueError:
            write_status = True
    if write_status:
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    print(f"Scanned {len(records)} promoted entries; {len(signals)} signals; {len(errors)} regional errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
