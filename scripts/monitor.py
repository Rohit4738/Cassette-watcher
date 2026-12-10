#!/usr/bin/env python3
"""Scan Epic's public free-games promotions feed continuously."""
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET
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
            "epicCreatedAt": item.get("creationDate"),
            "epicUpdatedAt": item.get("lastModifiedDate"),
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



YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@vgaming4/posts"


def extract_initial_data(page):
    """Extract YouTube's embedded initial JSON without evaluating page scripts."""
    import re
    match = re.search(r"(?:var\s+)?ytInitialData\s*=\s*", page)
    if not match:
        raise ValueError("YouTube did not include public Posts page data")
    start = page.find("{", match.end())
    if start < 0:
        raise ValueError("YouTube Posts page data was malformed")
    depth, quoted, escaped = 0, False, False
    for index in range(start, len(page)):
        char = page[index]
        if quoted:
            if escaped: escaped = False
            elif char == "\\": escaped = True
            elif char == '"': quoted = False
            continue
        if char == '"': quoted = True
        elif char == "{": depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0: return json.loads(page[start:index + 1])
    raise ValueError("YouTube Posts page JSON was incomplete")


def _text_value(value):
    if not isinstance(value, dict): return ""
    if value.get("simpleText"): return value["simpleText"]
    return "".join(run.get("text", "") for run in value.get("runs", []) if isinstance(run, dict))


def get_latest_community_posts():
    """Read VGaming's newest public Community posts from its Posts tab."""
    req = Request(YOUTUBE_CHANNEL_URL, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    with urlopen(req, timeout=25) as response:
        page = response.read().decode("utf-8", errors="replace")
    data = extract_initial_data(page)
    renderers = []
    def walk(node):
        if isinstance(node, dict):
            renderer = node.get("backstagePostRenderer")
            if isinstance(renderer, dict): renderers.append(renderer)
            for value in node.values(): walk(value)
        elif isinstance(node, list):
            for value in node: walk(value)
    walk(data)
    posts, seen = [], set()
    for item in renderers:
        post_id = item.get("postId")
        if not post_id or post_id in seen: continue
        seen.add(post_id)
        attachment = item.get("backstageAttachment") or {}
        image_data = (attachment.get("backstageImageRenderer") or {}).get("image") or {}
        images = list(dict.fromkeys(t.get("url") for t in image_data.get("thumbnails") or [] if t.get("url")))
        poll = []
        poll_renderer = attachment.get("pollRenderer") or {}
        for option in poll_renderer.get("choices") or []:
            choice = _text_value(option.get("text") or option.get("textContent") or {})
            if choice: poll.append(choice)
        posts.append({
            "postId": post_id, "text": _text_value(item.get("contentText")),
            "publishedText": _text_value(item.get("publishedTimeText")),
            "url": "https://www.youtube.com/post/" + post_id,
            "images": images[-4:], "pollChoices": poll,
        })
        if len(posts) == 3: break
    if not posts: raise ValueError("No public Community posts were found on VGaming's Posts tab")
    return posts


def fingerprint(record):
    keys = ("title", "description", "offerType", "pageSlug", "keyImages",
            "categories", "currentOffers", "upcomingOffers", "epicCreatedAt", "epicUpdatedAt")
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

    records, errors = [], []
    community_posts = previous_latest.get("communityPosts", [])
    community_error = None
    try:
        community_posts = get_latest_community_posts()
    except Exception as exc:
        community_error = f"VGaming Community posts: {type(exc).__name__}: {exc}"
        print(community_error, file=sys.stderr)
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

    # Candidate hints are derived only from public upcoming 100% offers or mystery placeholders.
    candidates = []
    for rec in records:
        title_lower = (rec.get("title") or "").lower()
        mystery = any(word in title_lower for word in ("mystery game", "secret game", "mystery"))
        free_upcoming = [offer for offer in (rec.get("upcomingOffers") or []) if offer.get("discountPercentage") == 100]
        if free_upcoming and not mystery:
            first_offer = min(free_upcoming, key=lambda x: x.get("startDate") or "9999")
            candidates.append({
                "title": rec["title"], "region": rec["region"], "storeUrl": rec.get("storeUrl"),
                "startDate": first_offer.get("startDate"), "confidence": "Strong public signal",
                "reason": "Epic's public feed lists an upcoming 100% discount. This does not guarantee it is a weekly mystery giveaway.",
            })
    candidates.sort(key=lambda x: x.get("startDate") or "9999")
    mystery_entries = [rec for rec in records if any(word in (rec.get("title") or "").lower() for word in ("mystery game", "secret game", "mystery"))]
    suspected = candidates[0] if candidates else ({
        "title": mystery_entries[0]["title"], "region": mystery_entries[0]["region"],
        "storeUrl": mystery_entries[0].get("storeUrl"),
        "startDate": (mystery_entries[0].get("upcomingOffers") or [{}])[0].get("startDate"),
        "confidence": "Placeholder only",
        "reason": "Epic has exposed a mystery-game placeholder, but not the game's identity.",
    } if mystery_entries else None)

    latest = {
        "scannedAt": scanned,
        "records": sorted(records, key=lambda r: (r["region"], r["title"].lower())),
        "signals": signals,
        "suspectedFreeGame": suspected,
        "communityPosts": community_posts,
        "communityPostsError": community_error,
        "errors": errors,
        "source": BASE,
        "note": "Epic timestamps are shown only when present in public catalog metadata. First detected is Cassette Watcher's observation time.",
    }
    comparable = lambda obj: {k: obj.get(k) for k in ("records", "signals", "errors", "communityPosts", "communityPostsError")}
    if comparable(latest) != comparable(previous_latest) or not latest_path.exists():
        latest_path.write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if new_fps != old_fps or new_first_seen != first_seen or not STATE.exists():
        STATE.write_text(json.dumps({
            "fingerprints": new_fps,
            "firstSeenAt": new_first_seen,
            "updatedAt": scanned,
        }, indent=2) + "\n", encoding="utf-8")

    ist = timezone(timedelta(hours=5, minutes=30))
    local_now = scanned_dt.astimezone(ist)
    next_scan_local = local_now.replace(second=0, microsecond=0)
    next_scan_local = next_scan_local.replace(minute=(next_scan_local.minute // 5) * 5) + timedelta(minutes=5)
    status = {
        "lastCheckedAt": scanned,
        "regionsChecked": [code for code, _ in REGIONS if not any(e.startswith(code + ":") for e in errors)],
        "errors": errors,
        "monitorInterval": "Every 5 minutes, 24 hours a day",
        "monitoringState": "Continuous monitoring",
        "nextScanAt": iso(next_scan_local),
    }
    old_status = read(status_path, {})
    if status != old_status or not status_path.exists():
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    print(f"Scanned {len(records)} promoted entries; {len(signals)} signals; {len(errors)} regional errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
