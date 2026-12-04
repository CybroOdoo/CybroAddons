import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/* =========================================================
   AvoVolt — Locations (station locator)
   ========================================================= */
function initAvovoltLocations() {

  // This asset is loaded globally by Odoo, but belongs only to the Locations page.
  // Exit before touching page-specific DOM or registering event listeners elsewhere.
  const page = document.querySelector('.avovolt-locations-page');
  if (!page || page.dataset.locationsInitialized === 'true') return;
  page.dataset.locationsInitialized = 'true';

  // Keep all page-element lookups scoped to this page, not the whole Odoo document.
  const $ = (s, c = page) => c.querySelector(s);
  const $$ = (s, c = page) => Array.from(c.querySelectorAll(s));
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[ch]);
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const mobileMQ = window.matchMedia('(max-width: 1024px)');

  /* =======================================================
     DATA
     ======================================================= */
  // Same equirectangular projection the India outline was generated with
  const project = (lon, lat) => ({ x: 50 + (lon - 68) / 29.5 * 900, y: 50 + (35.5 - lat) / 27.5 * 900 });

  const CITIES = {
    Delhi:      { lon: 77.21, lat: 28.61, side: 'r' },
    Chandigarh: { lon: 76.78, lat: 30.73, side: 'r' },
    Jaipur:     { lon: 75.79, lat: 26.91, side: 'l' },
    Lucknow:    { lon: 80.95, lat: 26.85, side: 'r' },
    Kolkata:    { lon: 88.36, lat: 22.57, side: 'r', inland: -Math.PI / 2 },
    Ahmedabad:  { lon: 72.57, lat: 23.02, side: 'r' },
    Mumbai:     { lon: 72.88, lat: 19.08, side: 'l', inland: 0 },
    Pune:       { lon: 73.86, lat: 18.52, side: 'r' },
    Goa:        { lon: 73.83, lat: 15.49, side: 'l', inland: 0 },
    Hyderabad:  { lon: 78.49, lat: 17.39, side: 'r' },
    Bengaluru:  { lon: 77.59, lat: 12.97, side: 't' },
    Mysuru:     { lon: 76.64, lat: 12.30, side: 'l' },
    Chennai:    { lon: 80.27, lat: 13.08, side: 'r', inland: Math.PI },
    Kochi:      { lon: 76.27, lat: 9.93,  side: 'l', inland: 0 },
  };
  Object.values(CITIES).forEach((c) => Object.assign(c, project(c.lon, c.lat)));

  const CORRIDORS = [
    ['Chandigarh', 'Delhi'], ['Delhi', 'Jaipur'], ['Jaipur', 'Ahmedabad'], ['Ahmedabad', 'Mumbai'],
    ['Mumbai', 'Pune'], ['Pune', 'Hyderabad'], ['Pune', 'Goa'], ['Goa', 'Bengaluru'],
    ['Hyderabad', 'Bengaluru'], ['Bengaluru', 'Mysuru'], ['Bengaluru', 'Chennai'], ['Mysuru', 'Kochi'],
    ['Hyderabad', 'Chennai'], ['Delhi', 'Lucknow'], ['Lucknow', 'Kolkata'], ['Chennai', 'Kolkata'],
  ];

  const AV = window.AvoVolt;
  if (!AV || !Array.isArray(AV.STATIONS) || typeof AV.statusOf !== 'function' || typeof AV.connectorsOf !== 'function') {
    const list = document.querySelector('#lxList');
    if (list) list.innerHTML = '<li class="lx-empty">Station data is not available. Please refresh or contact support.</li>';
    return;
  }
  const { STATIONS } = AV;

  // Spread each city's stations around its centre so pins never overlap:
  // a golden-angle spiral inland, or a fan pointing away from the sea for coastal cities
  Object.keys(CITIES).forEach((name, ci) => {
    const c = CITIES[name];
    STATIONS.filter((s) => s.city === name).forEach((s, i) => {
      const coastal = c.inland !== undefined;
      const a = coastal ? c.inland + ((i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.75) : i * 2.39996 + ci;
      const r = i === 0 ? 0 : coastal ? 3.4 + 2.4 * Math.sqrt(i) : 3.2 + 3.1 * Math.sqrt(i);
      s.x = c.x + Math.cos(a) * r;
      s.y = c.y + Math.sin(a) * r;
    });
  });

  const AMENITIES = {
    'Ultra Hub': ['Members lounge', 'Café', 'Restrooms', 'Wi-Fi', 'Covered bays'],
    'City Point': ['Café nearby', 'Restrooms', 'Wi-Fi'],
    'Destination': ['Dining', 'Valet', 'Restrooms'],
  };

  const { connectorsOf, statusOf } = AV;
  const byId = (id) => STATIONS.find((s) => s.id === id);
  const inCity = (city) => STATIONS.filter((s) => s.city === city);

  /* =======================================================
     STATE
     ======================================================= */
  const state = { city: 'All', q: '', filters: new Set(), station: null };

  const matches = (s) => {
    const q = state.q.toLowerCase();
    if (q && !`${esc(s.name)} ${esc(s.area)} ${esc(s.city)} ${esc(s.pin)} ${esc(s.id)}`.toLowerCase().includes(q)) return false;
    if (state.filters.has('available') && s.avail === 0) return false;
    if (state.filters.has('150') && s.kw < 150) return false;
    if (state.filters.has('300') && s.kw < 300) return false;
    if (state.filters.has('247') && s.hours !== '24/7') return false;
    return true;
  };
  const visibleStations = () => STATIONS
    .filter((s) => (state.city === 'All' || s.city === state.city) && matches(s))
    .sort((a, b) => (state.city === 'All' ? a.city.localeCompare(b.city) : 0) || b.avail - a.avail || b.kw - a.kw);

  const syncUrl = () => {
    const p = new URLSearchParams();
    if (state.station) p.set('station', state.station);
    else if (state.city !== 'All') p.set('city', state.city.toLowerCase());
    const qs = p.toString();
    history.replaceState(null, '', qs ? `?${qs}` : location.pathname);
  };

  /* =======================================================
     MAP — camera
     ======================================================= */
  const map = $('#lxMap');
  const svg = $('#lxSvg');
  const gCorr = $('#lxCorridors'), gNodes = $('#lxNodes'), gPins = $('#lxPins');
  const dots = $('#lxDots');
  // measured lazily: on phones the map starts hidden, and a hidden SVG reports a zero-size box
  let india = $('#lxIndia').getBBox();

  const cam = { cx: 0, cy: 0, w: 1 };
  let base = { cx: 0, cy: 0, w: 1 };
  let vw = 1, vh = 1;

  // screen space taken by the overlays at the top and bottom of the map
  const insets = () => (mobileMQ.matches ? { top: 64, bottom: 104 } : { top: 76, bottom: 112 });
  const measure = () => {
    if (!india.width) india = $('#lxIndia').getBBox();
    const r = map.getBoundingClientRect();
    vw = Math.max(1, r.width); vh = Math.max(1, r.height);
    const { top, bottom } = insets();
    const pad = 1.06;
    const w = Math.max(india.width * pad, india.height * pad * vw / Math.max(120, vh - top - bottom));
    base = { cx: india.x + india.width / 2, cy: india.y + india.height / 2 + (bottom - top) / 2 * (w / vw), w };
  };

  const ZOOM_SHOW_PINS = 0.32; // below this fraction of the base width, station pins replace city nodes
  const apply = () => {
    const h = cam.w * vh / vw;
    svg.setAttribute('viewBox', `${cam.cx - cam.w / 2} ${cam.cy - h / 2} ${cam.w} ${h}`);
    const u = cam.w / vw; // map units per screen pixel
    svg.style.setProperty('--u', u);
    dots.setAttribute('patternTransform', `scale(${u})`);
    const scale = ` scale(${u})`;
    $$('[data-t]', svg).forEach((n) => n.setAttribute('transform', n.dataset.t + scale));
    map.classList.toggle('is-zoomed', cam.w < base.w * ZOOM_SHOW_PINS);
  };

  let anim = 0;
  const flyTo = (target, instant = false) => {
    cancelAnimationFrame(anim);
    if (instant || reduceMotion) { Object.assign(cam, target); apply(); return; }
    const from = { ...cam }, start = performance.now();
    const dur = 900;
    const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const step = (now) => {
      const t = Math.min(1, (now - start) / dur), e = ease(t);
      cam.cx = from.cx + (target.cx - from.cx) * e;
      cam.cy = from.cy + (target.cy - from.cy) * e;
      cam.w = Math.exp(Math.log(from.w) + (Math.log(target.w) - Math.log(from.w)) * e); // zoom feels linear
      apply();
      if (t < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  };

  const cityView = (city) => {
    const list = inCity(city);
    const xs = list.map((s) => s.x), ys = list.map((s) => s.y);
    const span = Math.max(Math.max(...xs) - Math.min(...xs), (Math.max(...ys) - Math.min(...ys)) * vw / vh, 22);
    const w = span * 3;
    const { top, bottom } = insets();
    return { cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2 + (bottom - top) / 2 * (w / vw), w };
  };
  const stationView = (s) => {
    const w = Math.min(cityView(s.city).w, 60);
    const { top, bottom } = insets();
    return { cx: s.x, cy: s.y + (bottom - top) / 2 * (w / vw), w };
  };
  const clampW = (w) => Math.min(base.w * 1.2, Math.max(base.w * 0.03, w));

  /* ---------- build map layers ---------- */
  const el = (tag, attrs = {}) => {
    const n = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
    return n;
  };

  CORRIDORS.forEach(([a, b]) => {
    const A = CITIES[a], B = CITIES[b];
    const mx = (A.x + B.x) / 2, my = (A.y + B.y) / 2;
    const dx = B.x - A.x, dy = B.y - A.y, len = Math.hypot(dx, dy), bend = len * 0.08;
    const d = `M ${A.x} ${A.y} Q ${mx - dy / len * bend} ${my + dx / len * bend} ${B.x} ${B.y}`;
    const g = el('g', { class: 'corridor', 'data-a': a, 'data-b': b });
    g.append(el('path', { d, class: 'corridor-base' }), el('path', { d, class: 'corridor-flow' }));
    gCorr.append(g);
  });

  // city nodes — drawn in screen pixels, counter-scaled by apply()
  Object.entries(CITIES).forEach(([name, c]) => {
    const n = inCity(name).length;
    const r = 5 + n * 1.1;
    const left = c.side === 'l', top = c.side === 't';
    const g = el('g', { class: 'node', tabindex: '0', role: 'button', 'data-city': name, 'aria-label': `${name}, ${n} stations` });
    g.dataset.t = `translate(${c.x} ${c.y})`;
    g.append(
      el('circle', { r: 44, class: 'node-glow', fill: 'url(#lxGlow)' }),
      el('circle', { r: r + 6, class: 'node-pulse' }),
      el('circle', { r, class: 'node-ring' }),
      el('circle', { r: 3, class: 'node-core' }),
    );
    const label = top
      ? el('text', { x: 0, y: -(r + 9), class: 'node-label', 'text-anchor': 'middle' })
      : el('text', { x: left ? -(r + 9) : r + 9, y: 4.5, class: 'node-label', 'text-anchor': left ? 'end' : 'start' });
    label.textContent = name;
    g.append(label);
    g.addEventListener('click', () => selectCity(name));
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectCity(name); } });
    g.addEventListener('mouseenter', () => highlightCorridors(name));
    g.addEventListener('mouseleave', () => highlightCorridors(state.city));
    gNodes.append(g);
  });

  // station pins
  STATIONS.forEach((s) => {
    const st = statusOf(s);
    const g = el('g', { class: `pin st-${st.cls}`, tabindex: '-1', role: 'button', 'data-id': s.id, 'aria-label': `${esc(s.name)}, ${s.avail} of ${s.total} free` });
    g.dataset.t = `translate(${s.x} ${s.y})`;
    const label = el('text', { y: -22, class: 'pin-label', 'text-anchor': 'middle' });
    label.textContent = s.name;
    const kw = el('text', { y: 3.5, class: 'pin-kw', 'text-anchor': 'middle' });
    kw.textContent = s.kw;
    g.append(
      el('circle', { r: 26, class: 'pin-pulse' }),
      el('circle', { r: 13, class: 'pin-body' }),
      kw, label,
    );
    g.addEventListener('click', () => openStation(s.id));
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openStation(s.id); } });
    gPins.append(g);
  });

  // distance rings around the selected city (1 map unit ≈ 3.65 km at this projection)
  const gRings = $('#lxRings');
  const KM = 900 / 29.5 / (111.32 * Math.cos(15 * Math.PI / 180)); // map units per km (lon scale at ~15°N)
  const drawRings = (city) => {
    gRings.innerHTML = '';
    if (city === 'All') return;
    const c = CITIES[city];
    [10, 20, 30, 40].forEach((km) => {
      const r = km * KM;
      gRings.append(el('circle', { cx: c.x, cy: c.y, r, class: 'lx-ring' }));
      const t = el('g', { class: 'lx-ring-tag' });
      t.dataset.t = `translate(${c.x} ${c.y - r})`;
      const label = el('text', { y: -5, 'text-anchor': 'middle' });
      label.textContent = `${km} km`;
      t.append(label);
      gRings.append(t);
    });
    apply();
  };

  const highlightCorridors = (city) => {
    $$('.corridor', gCorr).forEach((g) => g.classList.toggle('is-hot', city !== 'All' && (g.dataset.a === city || g.dataset.b === city)));
  };

  const paintMap = () => {
    const visible = new Set(visibleStations().map((s) => s.id));
    const zoomed = map.classList.contains('is-zoomed');
    $$('.pin', gPins).forEach((p) => {
      p.classList.toggle('is-muted', !visible.has(p.dataset.id));
      p.classList.toggle('is-active', p.dataset.id === state.station);
      p.setAttribute('tabindex', zoomed ? '0' : '-1');
    });
    $$('.node', gNodes).forEach((n) => n.classList.toggle('is-active', n.dataset.city === state.city));
    const ringCity = state.city !== 'All' ? state.city : (state.station ? byId(state.station).city : 'All');
    if (gRings.dataset.city !== ringCity) { gRings.dataset.city = ringCity; drawRings(ringCity); }
    gNodes.classList.toggle('has-active', state.city !== 'All');
    highlightCorridors(state.city);

    // breadcrumb + stat strip
    const crumbCity = $('#lxCrumbCity');
    crumbCity.hidden = state.city === 'All';
    crumbCity.textContent = state.city;
    $('#lxCrumbRoot').classList.toggle('is-link', state.city !== 'All');
    const scope = state.city === 'All' ? STATIONS : inCity(state.city);
    const free = scope.reduce((n, s) => n + s.avail, 0);
    $('#lxMapStat').innerHTML = `
      <div><span class="mono-xs">Stations</span><b>${scope.length}</b></div>
      <div><span class="mono-xs">Chargers free</span><b class="accent">${free}</b></div>
      <div><span class="mono-xs">${state.city === 'All' ? 'Cities' : 'Peak power'}</span><b>${state.city === 'All' ? Object.keys(CITIES).length : Math.max(...scope.map((s) => s.kw)) + '<small>kW</small>'}</b></div>`;
  };

  /* ---------- map interactions ---------- */
  $('#lxZoomIn').addEventListener('click', () => flyTo({ ...cam, w: clampW(cam.w / 1.8) }));
  $('#lxZoomOut').addEventListener('click', () => flyTo({ ...cam, w: clampW(cam.w * 1.8) }));
  $('#lxZoomReset').addEventListener('click', () => selectCity('All'));
  $('#lxCrumbRoot').addEventListener('click', () => selectCity('All'));

  // wheel zoom around the cursor
  map.addEventListener('wheel', (e) => {
    if (!e.target.closest('.lx-svg')) return;
    e.preventDefault();
    cancelAnimationFrame(anim);
    const r = map.getBoundingClientRect();
    const fx = (e.clientX - r.left) / vw - 0.5, fy = (e.clientY - r.top) / vh - 0.5;
    const h = cam.w * vh / vw;
    const px = cam.cx + fx * cam.w, py = cam.cy + fy * h;
    const w = clampW(cam.w * Math.exp(e.deltaY * 0.0015));
    cam.cx = px - fx * w; cam.cy = py - fy * (w * vh / vw); cam.w = w;
    apply(); paintMap();
  }, { passive: false });

  // The empty SVG map is decorative. Keep background clicks from reaching
  // Odoo's document-level link handler, which attempts to resolve the SVG
  // target as a navigation URL. Station and city controls keep their handlers.
  svg.addEventListener('click', (event) => {
    if (!event.target.closest('.node, .pin')) {
      event.stopPropagation();
    }
  });

  // drag to pan (mouse / pen; touch keeps native page scrolling)
  let drag = null;
  svg.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'touch' || e.button !== 0) return;
    drag = { x: e.clientX, y: e.clientY, cx: cam.cx, cy: cam.cy, moved: false };
  });
  window.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    if (!drag.moved) { drag.moved = true; cancelAnimationFrame(anim); map.classList.add('is-dragging'); }
    cam.cx = drag.cx - dx * cam.w / vw;
    cam.cy = drag.cy - dy * cam.w / vw;
    apply();
  });
  window.addEventListener('pointerup', () => {
    if (drag && drag.moved) {
      // swallow the click that follows a drag
      window.addEventListener('click', (ev) => ev.stopPropagation(), { capture: true, once: true });
      paintMap();
    }
    drag = null; map.classList.remove('is-dragging');
  });

  /* =======================================================
     PANEL
     ======================================================= */
  const views = $('#lxViews');
  const list = $('#lxList');
  const detail = $('#lxDetail');
  const cities = $('#lxCities');

  const countUp = (node, to) => {
    const from = parseFloat(node.dataset.v || '0');
    node.dataset.v = to;
    if (reduceMotion || from === to) { node.textContent = to; return; }
    const start = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - start) / 500);
      node.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };

  /* ---------- city tabs ---------- */
  const cityOrder = Object.keys(CITIES).sort((a, b) => inCity(b).length - inCity(a).length || a.localeCompare(b));
  cities.innerHTML = ['All', ...cityOrder].map((c) => `
    <button class="lx-city" role="tab" data-city="${c}" aria-selected="false">${c === 'All' ? 'All India' : c}<span>${c === 'All' ? STATIONS.length : inCity(c).length}</span></button>`).join('');
  cities.addEventListener('click', (e) => { const b = e.target.closest('.lx-city'); if (b) selectCity(b.dataset.city); });

  const paintCities = () => {
    $$('.lx-city', cities).forEach((t) => {
      const on = t.dataset.city === state.city;
      t.setAttribute('aria-selected', String(on));
      if (on) {
        const out = t.offsetLeft < cities.scrollLeft || t.offsetLeft + t.offsetWidth > cities.scrollLeft + cities.clientWidth;
        if (out) cities.scrollTo({ left: t.offsetLeft - 16, behavior: reduceMotion ? 'auto' : 'smooth' });
      }
    });
  };

  /* ---------- list ---------- */
  const row = (s, i) => {
    const st = statusOf(s);
    return `
      <li style="--i:${i}">
        <button class="lx-row${s.id === state.station ? ' is-active' : ''}" data-id="${esc(s.id)}">
          <span class="lx-row-kw"><b>${s.kw}</b><small>kW</small></span>
          <span class="lx-row-main">
            <span class="lx-row-name">${esc(s.name)}</span>
            <span class="lx-row-sub">${esc(s.area)}, ${esc(s.city)}</span>
          </span>
          <span class="lx-row-av st-${st.cls}">
            <span><b>${s.avail}</b>/${s.total}</span>
            <small>${st.label}</small>
          </span>
        </button>
      </li>`;
  };

  let leaveTimer;
  const paintList = (animate = true) => {
    const data = visibleStations();
    const draw = () => {
      list.innerHTML = data.map(row).join('');
      list.classList.remove('is-leaving');
      $('#lxEmpty').hidden = data.length > 0;
      countUp($('#lxCount'), data.length);
      countUp($('#lxFree'), data.reduce((n, s) => n + s.avail, 0));
    };
    clearTimeout(leaveTimer);
    if (!animate || reduceMotion) { draw(); return; }
    list.classList.add('is-leaving');
    leaveTimer = setTimeout(draw, 160);
  };

  list.addEventListener('click', (e) => { const b = e.target.closest('.lx-row'); if (b) openStation(b.dataset.id); });
  list.addEventListener('mouseover', (e) => {
    const b = e.target.closest('.lx-row');
    $$('.pin', gPins).forEach((p) => p.classList.toggle('is-hover', !!b && p.dataset.id === b.dataset.id));
    const s = b && byId(b.dataset.id);
    $$('.node', gNodes).forEach((n) => n.classList.toggle('is-hover', !!s && n.dataset.city === s.city));
  });
  list.addEventListener('mouseleave', () => $$('.pin, .node', svg).forEach((n) => n.classList.remove('is-hover')));

  /* ---------- detail ---------- */
  const renderDetail = (s) => {
    const st = statusOf(s);
    const bays = Array.from({ length: s.total }, (_, k) => `<i class="${k < s.avail ? 'on' : ''}"></i>`).join('');
    const maps = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${esc(s.area)}, ${esc(s.city)} ${esc(s.pin)}`)}`;
    detail.innerHTML = `
      <div class="lxd">
        <div class="lxd-top">
        <button class="lxd-back" id="lxBack"><span aria-hidden="true"><iconify-icon icon="lucide:arrow-left"></iconify-icon></span> ${state.city === 'All' ? 'All stations' : `${esc(s.city)} stations`}</button>
        <button class="lxd-mapbtn" type="button" id="lxShowMap"><iconify-icon icon="lucide:map-pin" aria-hidden="true"></iconify-icon>View on map</button>
        </div>

        <p class="lxd-eyebrow mono-xs">${esc(s.format)}<span>·</span>${esc(s.id)}</p>
        <h2 class="lxd-name">${esc(s.name)}</h2>
        <p class="lxd-addr">${esc(s.area)}, ${esc(s.city)} ${esc(s.pin)}</p>

        <div class="lxd-status">
          <div class="lxd-free"><b class="st-${st.cls}">${s.avail}</b><span>of ${s.total} bays free</span></div>
          <span class="lxd-pill st-${st.cls} mono-xs"><i></i>${st.label}</span>
        </div>
        <div class="lxd-bays" style="grid-template-columns:repeat(${s.total},1fr)" aria-hidden="true">${bays}</div>

        <dl class="lxd-specs">
          <div><dt class="mono-xs">Max power</dt><dd>${s.kw}<small>kW</small></dd></div>
          <div><dt class="mono-xs">Price</dt><dd>₹${s.price}<small>/kWh</small></dd></div>
          <div><dt class="mono-xs">Hours</dt><dd>${esc(s.hours)}</dd></div>
        </dl>

        <h3 class="lxd-h mono-xs">Connectors</h3>
        <ul class="lxd-conn">
          ${connectorsOf(s).map((c) => `
            <li>
              <span class="lxd-conn-type">${esc(c.type)}<small>${esc(c.kind)}</small></span>
              <span class="lxd-conn-free ${c.free ? 'st-avail' : 'st-busy'}">${c.free}/${c.total} free</span>
            </li>`).join('')}
        </ul>

        <h3 class="lxd-h mono-xs">Amenities</h3>
        <ul class="lxd-amen">${AMENITIES[s.format].map((a) => `<li>${esc(a)}</li>`).join('')}</ul>
      </div>
      <div class="lxd-actions">
        <a class="btn btn-primary" href="${maps}" target="_blank" rel="noopener">Navigate <span class="btn-arrow" aria-hidden="true"><iconify-icon icon="lucide:arrow-up-right"></iconify-icon></span></a>
        <button class="btn btn-outline" type="button" data-book data-station="${esc(s.id)}">Book a spot</button>
      </div>`;
    $('#lxBack').addEventListener('click', closeStation);
    $('#lxShowMap').addEventListener('click', () => { setMView('map'); scrollPanelIntoView(); });
  };

  /* =======================================================
     ACTIONS
     ======================================================= */
  /* ---------- phones & tablets: List | Map switch (hidden on desktop) ---------- */
  const lx = $('.lx');
  const currentView = () => (state.station ? stationView(byId(state.station)) : state.city !== 'All' ? cityView(state.city) : base);
  function setMView(mode) {
    lx.dataset.mview = mode;
    $$('.lx-mview button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mode === mode)));
    if (mode === 'map') {
      // the map was hidden, so re-measure it before framing the current city or station
      requestAnimationFrame(() => { measure(); Object.assign(cam, currentView()); apply(); paintMap(); });
    }
  }
  $$('.lx-mview button').forEach((b) => b.addEventListener('click', () => setMView(b.dataset.mode)));

  const scrollPanelIntoView = () => {
    if (!mobileMQ.matches) return;
    const top = $('.lx-panel').getBoundingClientRect().top + window.scrollY - 64;
    window.scrollTo({ top, behavior: reduceMotion ? 'auto' : 'smooth' });
  };

  function selectCity(city, { fly = true } = {}) {
    state.city = city;
    state.station = null;
    views.dataset.view = 'list';
    paintCities();
    paintList();
    if (fly) flyTo(city === 'All' ? base : cityView(city));
    paintMap();
    syncUrl();
    // re-evaluate pin focusability once the camera settles
    setTimeout(paintMap, reduceMotion ? 0 : 950);
  }

  function openStation(id, { fly = true, scroll = true } = {}) {
    const s = byId(id);
    if (!s) return;
    if (mobileMQ.matches && lx.dataset.mview === 'map') setMView('list'); // a pin tap opens the details
    if (state.city !== 'All' && state.city !== s.city) { state.city = s.city; paintCities(); paintList(false); }
    state.station = id;
    renderDetail(s);
    views.dataset.view = 'detail';
    views.scrollTop = 0;
    $$('.lx-row', list).forEach((r) => r.classList.toggle('is-active', r.dataset.id === id));
    if (fly) flyTo(stationView(s));
    paintMap();
    syncUrl();
    setTimeout(paintMap, reduceMotion ? 0 : 950);
    if (scroll) scrollPanelIntoView();
    detail.focus({ preventScroll: true });
  }

  function closeStation() {
    const s = byId(state.station);
    state.station = null;
    views.dataset.view = 'list';
    $$('.lx-row', list).forEach((r) => r.classList.remove('is-active'));
    flyTo(state.city === 'All' ? base : cityView(state.city));
    paintMap();
    syncUrl();
    setTimeout(paintMap, reduceMotion ? 0 : 950);
    const back = s && list.querySelector(`[data-id="${esc(s.id)}"]`);
    if (back) back.focus({ preventScroll: true });
  }

  /* ---------- search & filters ---------- */
  const search = $('#lxSearch');
  let debounce;
  search.addEventListener('input', () => {
    clearTimeout(debounce);
    debounce = setTimeout(() => {
      state.q = search.value.trim();
      if (views.dataset.view === 'detail') { state.station = null; views.dataset.view = 'list'; }
      paintList(); paintMap();
    }, 160);
  });
  $('#lxSearchForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const first = visibleStations()[0];
    if (first) openStation(first.id);
  });

  $$('.lx-chip').forEach((chip) => chip.addEventListener('click', () => {
    const k = chip.dataset.filter;
    const on = !state.filters.has(k);
    on ? state.filters.add(k) : state.filters.delete(k);
    chip.setAttribute('aria-pressed', String(on));
    paintList(); paintMap();
  }));

  $('#lxClear').addEventListener('click', () => {
    state.q = ''; search.value = '';
    state.filters.clear();
    $$('.lx-chip').forEach((c) => c.setAttribute('aria-pressed', 'false'));
    selectCity('All');
  });

  // keyboard: "/" focuses search, Esc closes the detail view
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && document.activeElement !== search && !/input|textarea/i.test(document.activeElement.tagName)) {
      e.preventDefault(); search.focus();
    } else if (e.key === 'Escape' && views.dataset.view === 'detail') {
      closeStation();
    }
  });

  /* =======================================================
     INIT
     ======================================================= */
  measure();
  Object.assign(cam, base);
  apply();

  const params = new URLSearchParams(location.search);
  const startStation = byId((params.get('station') || '').toUpperCase());
  const startCity = Object.keys(CITIES).find((c) => c.toLowerCase() === (params.get('city') || '').toLowerCase());

  paintCities();
  paintList(false);
  if (startStation) {
    state.city = startStation.city;
    paintCities(); paintList(false);
    openStation(startStation.id, { fly: false, scroll: false });
    flyTo(stationView(startStation), true);
  } else if (startCity) {
    selectCity(startCity, { fly: false });
    flyTo(cityView(startCity), true);
  }
  paintMap();

  let resizeT;
  window.addEventListener('resize', () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => {
      const wasBase = Math.abs(cam.w - base.w) < 1;
      measure();
      if (wasBase) Object.assign(cam, base);
      apply(); paintMap();
    }, 120);
  });
}

class AvovoltLocationsInteraction extends Interaction {
  static selector = ".avovolt-locations-page";

  start() {
    initAvovoltLocations();
  }
}

registry.category("public.interactions").add(
  "theme_avovolt.locations",
  AvovoltLocationsInteraction
);
