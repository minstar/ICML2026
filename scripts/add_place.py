#!/usr/bin/env python3
"""
add_place.py — turn a Google Maps share URL into a structured place entry.

You (minstar) just paste a Google Maps link; this resolves the place name and
its latitude/longitude and appends a tidy record to one of the data files that
the website reads:

    data/restaurants.json   ->  the "Eat" section   (your 맛집)
    data/places.json        ->  the "Explore" section (your 추천 명소)

------------------------------------------------------------------------------
QUICK START
------------------------------------------------------------------------------
    # add one restaurant
    python scripts/add_place.py \
        --url "https://maps.app.goo.gl/XXXXXXXX" \
        --category korean_bbq \
        --note "My go-to galbi spot — 10 min walk from COEX. Get the marinated short rib." \
        --file data/restaurants.json

    # add one place to visit
    python scripts/add_place.py \
        --url "https://maps.app.goo.gl/YYYYYYYY" \
        --category sight \
        --note "Beautiful temple right across from COEX." \
        --file data/places.json

    # just resolve & print, don't write anything
    python scripts/add_place.py --url "..." --dry-run

    # batch: a TSV file with columns  url <TAB> category <TAB> note  (header row optional)
    python scripts/add_place.py --batch my_list.tsv --file data/restaurants.json

    # auto-resolve couldn't find coordinates? pass them yourself
    # (open the link, the URL bar shows .../@37.5125,127.0590,17z — copy those two numbers)
    python scripts/add_place.py --url "..." --lat 37.5125 --lng 127.0590 \
        --name "Place name" --category cafe --note "..." --file data/restaurants.json

Valid categories (each gets its own pin colour + emoji on the map):
    restaurant korean_bbq noodle cafe bakery dessert bar sight nature
    shopping culture market view venue
(unknown categories still work — they just fall back to a default pin.)

Requires: requests  ->  pip install requests
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
import urllib.parse

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("This script needs the 'requests' package:  pip install requests")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

KNOWN_CATEGORIES = {
    "restaurant", "korean_bbq", "noodle", "cafe", "bakery", "dessert", "bar",
    "sight", "nature", "shopping", "culture", "market", "view", "venue",
}


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #
def fetch(url: str) -> tuple[str, str]:
    """Follow redirects (short links -> full Maps URL); return (final_url, body)."""
    resp = requests.get(
        url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
        timeout=20, allow_redirects=True,
    )
    return resp.url, resp.text


# Coordinate sources in priority order. Confidence matters: a real Google Maps
# "Share" link resolves to a URL carrying the exact marker (!3d!4d) — trust it.
# Coordinates scraped from the page HTML are unreliable (a name-only/ambiguous
# link can surface the WRONG place's coords), so they are flagged low-confidence.
_URL_PATTERNS = [
    ("marker", r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)"),            # the selected place marker
    ("center", r"@(-?\d+\.\d+),(-?\d+\.\d+)"),                 # map centre in the URL
    ("query",  r"[?&](?:q|query|ll|center|destination|daddr)=(-?\d+\.\d+)%2C(-?\d+\.\d+)"),
    ("query",  r"[?&](?:q|query|ll|center|destination|daddr)=(-?\d+\.\d+),(-?\d+\.\d+)"),
]
# Only the explicit marker is worth reading out of the page body, and even then
# it is treated as low-confidence because a disambiguation page can list several.
_BODY_PATTERNS = [
    ("body", r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)"),
]

# A high-confidence fix needs no human check; anything else should be eyeballed.
HIGH_CONFIDENCE = {"marker"}


def _plausible(lat: float, lng: float) -> bool:
    return -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0


def extract_coords(final_url: str, body: str):
    """Return (lat, lng, confidence). confidence in {marker,center,query,body,None}."""
    for source, patterns in ((final_url, _URL_PATTERNS), (body, _BODY_PATTERNS)):
        if not source:
            continue
        for confidence, pat in patterns:
            m = re.search(pat, source)
            if m:
                lat, lng = float(m.group(1)), float(m.group(2))
                if _plausible(lat, lng):
                    return lat, lng, confidence
    return None, None, None


def extract_name(final_url: str, body: str) -> str | None:
    # 1) /place/<Name>/ segment of the resolved URL
    m = re.search(r"/place/([^/@?]+)", final_url)
    if m:
        name = urllib.parse.unquote_plus(m.group(1)).strip()
        if name and not re.fullmatch(r"-?\d+\.\d+,-?\d+\.\d+", name):
            return name
    # 2) page metadata
    for pat in (
        r'<meta\s+property=["\']og:title["\']\s+content=["\']([^"\']+)["\']',
        r'<meta\s+itemprop=["\']name["\']\s+content=["\']([^"\']+)["\']',
        r"<title>([^<]+)</title>",
    ):
        m = re.search(pat, body, re.IGNORECASE)
        if m:
            name = html_lib.unescape(m.group(1)).strip()
            name = re.sub(r"\s*[-·|]\s*Google\s*(Maps|지도).*$", "", name).strip()
            if name and name.lower() not in {"google maps", "google 지도"}:
                return name
    return None


def parse_dir_destination(url: str):
    """A /maps/dir/ route link: return the DESTINATION as {name,lat,lng}, or None.

    Direction URLs encode each stop as !1d<LONGITUDE>!2d<LATITUDE> (note: lng
    first — the opposite order of a place link's !3d<lat>!4d<lng>). The last pair
    is the destination; the path segment before /data= holds its name+address.
    """
    pairs = re.findall(r"!1d(-?\d+\.\d+)!2d(-?\d+\.\d+)", url)
    if not pairs:
        return None
    lng, lat = float(pairs[-1][0]), float(pairs[-1][1])
    if not _plausible(lat, lng):
        return None
    name = None
    m = re.search(r"/maps/dir/(.+?)(?:/data=|/@|[?#]|$)", url)
    if m:
        dest = urllib.parse.unquote_plus(m.group(1).split("/")[-1])
        name = dest.split(",")[0].strip() or None
    return {"name": name, "lat": lat, "lng": lng}


def resolve(url: str) -> dict:
    final_url, body = fetch(url)
    name = extract_name(final_url, body)
    lat, lng, confidence = extract_coords(final_url, body)
    return {"name": name, "lat": lat, "lng": lng,
            "confidence": confidence, "final_url": final_url}


# --------------------------------------------------------------------------- #
# Record building + file I/O
# --------------------------------------------------------------------------- #
def build_record(url, category, note, name=None, name_ko=None,
                 lat=None, lng=None, tags=None, near_venue=False) -> dict:
    """Resolve missing fields from the URL, then assemble one place record."""
    confidence = "manual" if (lat is not None and lng is not None) else None
    if (name is None or lat is None or lng is None) and url:
        # Offline first: a full Maps URL already embeds the name and !3d!4d marker,
        # so there's no need to hit the network. Short links fall through to fetch.
        if "/maps/dir/" in url:                       # route link -> destination
            dest = parse_dir_destination(url)
            if dest:
                name = name or dest["name"]
                if lat is None:
                    lat, lng, confidence = dest["lat"], dest["lng"], "marker"
        off_lat, off_lng, off_conf = extract_coords(url, "")
        if name is None:
            name = extract_name(url, "")
        if lat is None and off_lat is not None:
            lat, lng, confidence = off_lat, off_lng, off_conf
        if name is None or lat is None or lng is None:
            info = resolve(url)
            name = name or info["name"]
            if lat is None:
                lat = info["lat"]
                confidence = info["confidence"]
            if lng is None:
                lng = info["lng"]

    rec = {
        "name": name,
        "name_ko": name_ko or "",
        "category": category,
        "note": note or "",
        "lat": lat,
        "lng": lng,
        "maps_url": url or "",
        "tags": tags or [],
    }
    if near_venue:
        rec["near_venue"] = True
    rec["_confidence"] = confidence       # transient: stripped before saving
    return rec


def load_data(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    return json.loads(text) if text else []


def save_data(path: str, data: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    clean = [{k: v for k, v in rec.items() if not k.startswith("_")} for rec in data]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _key(rec: dict) -> tuple:
    if rec.get("lat") is not None and rec.get("lng") is not None:
        return (round(rec["lat"], 5), round(rec["lng"], 5))
    return ((rec.get("name") or "").strip().lower(), "")


def append_record(path: str, rec: dict) -> str:
    """Append (or update in place if same location/name already exists)."""
    data = load_data(path)
    k = _key(rec)
    for i, existing in enumerate(data):
        if _key(existing) == k:
            data[i] = {**existing, **{kk: vv for kk, vv in rec.items() if vv not in (None, "", [])}}
            save_data(path, data)
            return "updated"
    data.append(rec)
    save_data(path, data)
    return "added"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def warn_record(rec: dict) -> None:
    if not rec.get("name"):
        print("  ⚠  could not auto-detect a NAME — pass --name", file=sys.stderr)
    if rec.get("lat") is None or rec.get("lng") is None:
        print("  ⚠  could not auto-detect COORDINATES — open the link and pass "
              "--lat/--lng (the .../@LAT,LNG,.. numbers in the URL bar)",
              file=sys.stderr)
    else:
        conf = rec.get("_confidence")
        if conf not in HIGH_CONFIDENCE and conf != "manual":
            print(f"  ⚠  low-confidence coordinates (source: {conf or 'none'}) — "
                  "double-check this pin on the map before trusting it. A proper "
                  "'Share' link contains the exact marker (!3d..!4d..).",
                  file=sys.stderr)
    if rec.get("category") not in KNOWN_CATEGORIES:
        print(f"  ⓘ  category '{rec.get('category')}' is not in the known set; "
              "it will use the default pin.", file=sys.stderr)


def do_one(args) -> dict:
    rec = build_record(
        url=args.url, category=args.category, note=args.note,
        name=args.name, name_ko=args.name_ko, lat=args.lat, lng=args.lng,
        tags=[t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None,
        near_venue=args.near_venue,
    )
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    warn_record(rec)
    return rec


def do_batch(args) -> list:
    records = []
    with open(args.batch, encoding="utf-8") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                print(f"  line {lineno}: need at least 'url<TAB>category' — skipped",
                      file=sys.stderr)
                continue
            url, category = parts[0].strip(), parts[1].strip()
            if url.lower() in {"url", "link"}:        # header row
                continue
            note = parts[2].strip() if len(parts) > 2 else ""
            name_ko = parts[3].strip() if len(parts) > 3 else None
            print(f"\n[{lineno}] resolving {url} ...", file=sys.stderr)
            rec = build_record(url=url, category=category, note=note, name_ko=name_ko)
            warn_record(rec)
            records.append(rec)
    return records


def main() -> None:
    p = argparse.ArgumentParser(description="Add a place from a Google Maps URL.")
    p.add_argument("--url", help="Google Maps share URL (short or full).")
    p.add_argument("--batch", help="TSV file: url<TAB>category<TAB>note[<TAB>name_ko] per line.")
    p.add_argument("--file", help="Data file to append to (data/restaurants.json | data/places.json).")
    p.add_argument("--category", default="restaurant", help="Category (see --help for the list).")
    p.add_argument("--note", default="", help="Your one-line recommendation.")
    p.add_argument("--name", help="Override the auto-detected English name.")
    p.add_argument("--name-ko", dest="name_ko", help="Korean name (handy for taxis / locals).")
    p.add_argument("--lat", type=float, help="Latitude (if auto-resolve fails).")
    p.add_argument("--lng", type=float, help="Longitude (if auto-resolve fails).")
    p.add_argument("--tags", help="Comma-separated tags, e.g. 'dinner,group,spicy'.")
    p.add_argument("--near-venue", action="store_true", help="Flag: walkable from COEX.")
    p.add_argument("--dry-run", action="store_true", help="Resolve & print only; don't write.")
    args = p.parse_args()

    if not args.url and not args.batch:
        p.error("give --url or --batch")

    records = do_batch(args) if args.batch else [do_one(args)]

    if args.dry_run or not args.file:
        if not args.file and not args.dry_run:
            print("\n(no --file given, nothing written — add --file data/restaurants.json to save)",
                  file=sys.stderr)
        return

    n_added = n_updated = 0
    for rec in records:
        if not rec.get("name") or rec.get("lat") is None:
            print(f"  ✗ skipped (incomplete): {rec.get('name') or rec.get('maps_url')}",
                  file=sys.stderr)
            continue
        result = append_record(args.file, rec)
        n_added += result == "added"
        n_updated += result == "updated"
    print(f"\n✓ {args.file}: {n_added} added, {n_updated} updated", file=sys.stderr)


if __name__ == "__main__":
    main()
