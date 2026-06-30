/* ============================================================
   Seoul × ICML 2026 — map + cards
   Loads data/*.json -> Leaflet map (filterable pins) + cards.
   ============================================================ */
'use strict';

// Category -> pin emoji, colour, label. Unknown categories use FALLBACK.
const CATEGORIES = {
  restaurant: { emoji: '🍽️', color: '#d9480f', label: 'Restaurant' },
  korean_bbq: { emoji: '🥩', color: '#c2255c', label: 'Korean BBQ' },
  noodle:     { emoji: '🍜', color: '#e8590c', label: 'Noodles' },
  cafe:       { emoji: '☕', color: '#8b5e34', label: 'Cafe' },
  bakery:     { emoji: '🥐', color: '#b07d3a', label: 'Bakery' },
  dessert:    { emoji: '🍰', color: '#e64980', label: 'Dessert' },
  bar:        { emoji: '🍸', color: '#7048e8', label: 'Bar' },
  sight:      { emoji: '🏛️', color: '#1c7ed6', label: 'Sight' },
  nature:     { emoji: '🌳', color: '#2f9e44', label: 'Nature' },
  shopping:   { emoji: '🛍️', color: '#f08c00', label: 'Shopping' },
  culture:    { emoji: '🎭', color: '#9c36b5', label: 'Culture' },
  market:     { emoji: '🧺', color: '#f59f00', label: 'Market' },
  view:       { emoji: '🌆', color: '#1098ad', label: 'View' },
  venue:      { emoji: '📍', color: '#e03131', label: 'ICML venue' },
};
const FALLBACK = { emoji: '📌', color: '#868e96', label: 'Place' };

// The conference venue (coords from COEX Convention & Exhibition Center).
const VENUE = {
  name: 'COEX — ICML 2026', name_ko: '코엑스', category: 'venue',
  note: 'The conference venue. Everything here is pinned around it.',
  lat: 37.5116828, lng: 127.059151,
  maps_url: 'https://www.google.com/maps/place/COEX/@37.5116828,127.059151,16z',
};

const cat = (c) => CATEGORIES[c] || FALLBACK;
const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const dirUrl = (p) => `https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lng}`;

let map;
const markerById = {};          // id -> Leaflet marker
const markersByCat = {};        // category -> [markers]

// ---------------------------------------------------------------- map
function makePin(category) {
  const c = cat(category);
  const cls = category === 'venue' ? 'pin venue' : 'pin';
  return L.divIcon({
    className: 'pin-wrap',
    html: `<div class="${cls}" style="background:${c.color}"><span>${c.emoji}</span></div>`,
    iconSize: [30, 30], iconAnchor: [15, 28], popupAnchor: [0, -28],
  });
}

function popupHtml(p) {
  return `<div class="popup">
      <p class="popup-title">${esc(p.name)}</p>
      ${p.name_ko ? `<p class="popup-ko">${esc(p.name_ko)}</p>` : ''}
      ${p.note ? `<p class="popup-note">${esc(p.note)}</p>` : ''}
      <div class="popup-links">
        ${p.maps_url ? `<a href="${esc(p.maps_url)}" target="_blank" rel="noopener">Google Maps ↗</a>` : ''}
        <a href="${dirUrl(p)}" target="_blank" rel="noopener">Directions ↗</a>
      </div>
    </div>`;
}

function addMarker(p, id) {
  const m = L.marker([p.lat, p.lng], { icon: makePin(p.category), title: p.name })
    .bindPopup(popupHtml(p));
  m.addTo(map);
  markerById[id] = m;
  (markersByCat[p.category] = markersByCat[p.category] || []).push(m);
  return m;
}

function focusPlace(id) {
  const m = markerById[id];
  if (!m) return;
  if (!map.hasLayer(m)) m.addTo(map);                 // un-hide if filtered out
  document.getElementById('map-section').scrollIntoView({ behavior: 'smooth' });
  map.setView(m.getLatLng(), 16, { animate: true });
  m.openPopup();
}

// ---------------------------------------------------------------- filters
function buildFilters(categoriesPresent) {
  const box = document.getElementById('filters');
  box.innerHTML = '';
  categoriesPresent.forEach((category) => {
    const c = cat(category);
    const pill = document.createElement('button');
    pill.className = 'filter-pill';
    pill.type = 'button';
    pill.setAttribute('aria-pressed', 'true');
    pill.dataset.cat = category;
    pill.innerHTML = `<span class="dot" style="background:${c.color}"></span>${c.emoji} ${esc(c.label)}`;
    pill.addEventListener('click', () => {
      const on = pill.getAttribute('aria-pressed') === 'true';
      pill.setAttribute('aria-pressed', String(!on));
      (markersByCat[category] || []).forEach((m) => {
        if (on) map.removeLayer(m); else m.addTo(map);
      });
    });
    box.appendChild(pill);
  });
}

// ---------------------------------------------------------------- cards
function cardHtml(p, id) {
  const c = cat(p.category);
  return `<article class="card" data-id="${id}">
      <div class="card-top">
        <span class="card-badge" style="background:${c.color}">${c.emoji} ${esc(c.label)}</span>
        ${p.near_venue ? '<span class="badge-near">🚶 near COEX</span>' : ''}
      </div>
      <h3>${esc(p.name)}</h3>
      ${p.name_ko ? `<p class="card-ko">${esc(p.name_ko)}</p>` : ''}
      <p class="card-note ${p.note ? '' : 'empty'}">${p.note ? esc(p.note) : 'A personal note is on the way.'}</p>
      ${p.tags && p.tags.length
        ? `<div class="card-tags">${p.tags.map((t) => `<span class="tag">#${esc(t)}</span>`).join('')}</div>`
        : ''}
      <div class="card-actions">
        <button class="btn btn-mini" type="button" data-focus="${id}">📍 Show on map</button>
        ${p.maps_url ? `<a class="btn btn-mini" href="${esc(p.maps_url)}" target="_blank" rel="noopener">Google Maps ↗</a>` : ''}
      </div>
    </article>`;
}

function renderCards(elId, items, prefix) {
  const el = document.getElementById(elId);
  if (!items.length) {
    el.innerHTML = '<p class="section-sub">Coming soon — check back as I add spots.</p>';
    return;
  }
  el.innerHTML = items.map((p, i) => cardHtml(p, `${prefix}-${i}`)).join('');
}

// ---------------------------------------------------------------- init
function init(eat, explore) {
  map = L.map('map', { scrollWheelZoom: false }).setView([VENUE.lat, VENUE.lng], 13);
  L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
    subdomains: 'abcd', maxZoom: 20,
  }).addTo(map);

  // venue first, then all places
  addMarker(VENUE, 'venue').openPopup();
  eat.forEach((p, i) => addMarker(p, `eat-${i}`));
  explore.forEach((p, i) => addMarker(p, `explore-${i}`));

  // fit to everything
  const all = Object.values(markerById);
  if (all.length) map.fitBounds(L.featureGroup(all).getBounds().pad(0.15));

  // filters for the categories actually present (venue always shown)
  const present = [...new Set([...eat, ...explore].map((p) => p.category))];
  buildFilters(present);

  // cards
  renderCards('eat-cards', eat, 'eat');
  renderCards('explore-cards', explore, 'explore');

  // card "Show on map" buttons (event delegation)
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-focus]');
    if (btn) focusPlace(btn.dataset.focus);
  });
}

// ---------------------------------------------------------------- load
function showFallback() {
  const el = document.getElementById('map-fallback');
  el.hidden = false;
  el.innerHTML = location.protocol === 'file:'
    ? '⚠️ Open this through a web server, not a file:// path. From this folder run '
      + '<code>python3 -m http.server</code> and visit <code>http://localhost:8000</code> '
      + '— or just view the published GitHub Pages site.'
    : '⚠️ Could not load the place data (data/restaurants.json, data/places.json).';
  ['eat-cards', 'explore-cards'].forEach((id) => {
    const c = document.getElementById(id);
    if (c) c.innerHTML = '<p class="section-sub">Data unavailable.</p>';
  });
}

async function load() {
  try {
    const grab = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u); return r.json(); });
    const [eat, explore] = await Promise.all([grab('data/restaurants.json'), grab('data/places.json')]);
    init(eat, explore);
  } catch (err) {
    console.error(err);
    showFallback();
  }
}

document.addEventListener('DOMContentLoaded', load);
