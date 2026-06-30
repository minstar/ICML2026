# Seoul × ICML 2026 — a local's guide

A small welcome site for everyone coming to **ICML 2026 at COEX, Seoul**: restaurants
I actually eat at and places around the city worth a detour, pinned on an interactive map.

- **About + contact** — a short intro and an email to reach me (`wjdalsquf@gmail.com`).
- **Map** — every spot pinned around COEX, with category filters.
- **Eat** — restaurants & dessert (`data/restaurants.json`).
- **Explore** — parks, views, a coffee pilgrimage (`data/places.json`).

No build step, no API keys. Plain HTML/CSS/JS + [Leaflet](https://leafletjs.com/) with
OpenStreetMap/CARTO tiles. Each pin links back to Google Maps for native directions.

---

## ✦ Add a place (the easy way)

You never edit JSON by hand. Copy a Google Maps **Share** link (or the URL from the
address bar) and let the script resolve the name + coordinates for you:

```bash
pip install requests   # one time

python3 scripts/add_place.py \
  --url "https://maps.app.goo.gl/XXXXXXXX" \
  --category korean_bbq \
  --note "My go-to galbi, 10 min from COEX. Order the marinated short rib." \
  --near-venue \
  --file data/restaurants.json
```

- `--file data/restaurants.json` → **Eat** section · `--file data/places.json` → **Explore** section
- `--category` (pin colour + emoji): `restaurant korean_bbq noodle cafe bakery dessert bar
  sight nature shopping culture market view`
- `--name-ko "한글 이름"` — Korean name (handy for taxis) · `--tags "dinner,group"` ·
  `--near-venue` — flags it as walkable from COEX · `--dry-run` — preview without writing

**Full Google Maps URLs and `/maps/dir/` route links resolve instantly (offline).**
Short `maps.app.goo.gl` links are followed over the network. A bare `/maps/search/...`
link has no coordinates — the script will say so; open the link and pass the numbers
from the `.../@37.5111,127.0596,17z` part of the URL:

```bash
python3 scripts/add_place.py --url "..." --name "Seoul Forest" \
  --lat 37.5443 --lng 127.0374 --category nature --file data/places.json
```

Adding several at once? Put `url <TAB> category <TAB> note` per line in a `.tsv` and run
`--batch list.tsv --file data/restaurants.json`.

> The resolver flags **low-confidence coordinates** (anything not taken from a real
> place marker). If you see that warning, eyeball the pin on the map before trusting it.

---

## ✦ Run it locally

```bash
python3 -m http.server 8000   # then open http://localhost:8000
```

Opening `index.html` straight from disk (`file://`) won't load the data — browsers block
`fetch()` on file URLs. Use the local server above, or just view the published site.

---

## ✦ Publish on GitHub Pages

**Settings → Pages → Build and deployment → Source: _Deploy from a branch_ → `main` / `/ (root)`.**
The site goes live at **https://minstar.github.io/ICML2026/**.

Or from the CLI:

```bash
gh api -X POST repos/minstar/ICML2026/pages -f "source[branch]=main" -f "source[path]=/"
```

---

## ✦ Structure

```
index.html            Hero · About+contact · Map · Eat · Explore · Tips
css/style.css         design system (warm, mobile-first)
js/app.js             loads data → Leaflet map (pins + filters) + cards
data/restaurants.json the Eat list
data/places.json      the Explore list
scripts/add_place.py  Google Maps URL → structured place record
.nojekyll             serve files as-is (no Jekyll processing)
```

### Data schema

Each entry in `data/*.json`:

```jsonc
{
  "name": "Hadongkwan",          // shown as the title
  "name_ko": "하동관",            // optional, shown under the title
  "category": "restaurant",       // drives pin colour + emoji
  "note": "Beef-soup institution since 1939.",
  "lat": 37.5111468,
  "lng": 127.0596712,
  "maps_url": "https://www.google.co.kr/maps/place/...",  // "Open in Google Maps"
  "tags": ["korean", "soup"],     // optional chips
  "near_venue": true              // optional 🚶 near-COEX badge
}
```
