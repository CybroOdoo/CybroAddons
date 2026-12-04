/* AvoVolt homepage interactions.
 * Based on the supplied standalone main.js.
 * Station availability is illustrative; submitted booking requests are stored as CRM leads.
 */
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { rpc } from "@web/core/network/rpc";

/* =========================================================
   AvoVolt — main.js (loaded on every page)
   1. Site interactions: header, menu, reveals, parallax, homepage visuals, footer
   2. Station data shared by the locator and the booking panel
   3. Booking panel ("Book a Spot")
   ========================================================= */

/* ---------------------------------------------------------
   1. Site interactions
   --------------------------------------------------------- */
function initSharedSiteInteractions() {

  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- Header ---------- */
  const header = $('#siteHeader');
  if (header) {
    const onScrollHeader = () => header.classList.toggle('is-scrolled', window.scrollY > 24);
    onScrollHeader();
    window.addEventListener('scroll', onScrollHeader, { passive: true });
  }

  /* ---------- Active nav link ---------- */
  const navLinks = $$('.primary-nav a');
  const navObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      navLinks.forEach((a) => {
        const href = a.getAttribute('href');
        if (href.startsWith('#')) a.classList.toggle('is-active', href === '#' + entry.target.id);
      });
    });
  }, { rootMargin: '-45% 0px -50% 0px' });
  $$('#wrap > section').forEach((s) => navObserver.observe(s));

  /* ---------- Mobile menu ---------- */
  const menuToggle = $('#menuToggle');
  const mobileMenu = $('#mobileMenu');
  if (menuToggle && mobileMenu) {
    const setMenu = (open) => {
      menuToggle.setAttribute('aria-expanded', String(open));
      menuToggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      mobileMenu.classList.toggle('is-open', open);
      mobileMenu.setAttribute('aria-hidden', String(!open));
      document.body.classList.toggle('menu-open', open);
    };
    menuToggle.addEventListener('click', () => setMenu(menuToggle.getAttribute('aria-expanded') !== 'true'));
    $$('a', mobileMenu).forEach((a) => a.addEventListener('click', () => setMenu(false)));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') setMenu(false); });
    const desktopQuery = window.matchMedia('(min-width: 1025px)');
    if (desktopQuery.addEventListener) desktopQuery.addEventListener('change', (e) => { if (e.matches) setMenu(false); });
    else if (desktopQuery.addListener) desktopQuery.addListener((e) => { if (e.matches) setMenu(false); });
  }

  /* ---------- Scroll reveal ---------- */
  const revealTargets = [...$$('[data-reveal]'), $('#timeline')].filter(Boolean);
  if (reduceMotion) {
    revealTargets.forEach((el) => el.classList.add('is-in'));
  } else {
    const revealObserver = new IntersectionObserver((entries, obs) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-in');
        obs.unobserve(entry.target);
      });
    }, { threshold: 0.14, rootMargin: '0px 0px -6% 0px' });
    revealTargets.forEach((el) => revealObserver.observe(el));
  }

  /* ---------- Parallax + hero port tracking ---------- */
  const parallaxEls = $$('[data-parallax]');
  const heroImg = $('#heroImg');
  const heroSection = $('.hero');
  const portGlow = $('#heroPortGlow');
  const PORT = { x: 0.66, y: 0.45 }; // charge-port position within the hero photo
  const port = { x: 0, y: 0, ready: false };

  const updatePort = () => {
    if (!heroImg || !heroSection || !portGlow || !heroImg.naturalWidth) return;
    const r = heroImg.getBoundingClientRect();
    const h = heroSection.getBoundingClientRect();
    const iw = heroImg.naturalWidth, ih = heroImg.naturalHeight;
    const s = Math.max(r.width / iw, r.height / ih);
    const dw = iw * s, dh = ih * s;
    const pos = getComputedStyle(heroImg).objectPosition.split(' ').map((v) => parseFloat(v) / 100);
    const ox = (r.width - dw) * (pos[0] ?? 0.5);
    const oy = (r.height - dh) * (pos[1] ?? 0.5);
    port.x = r.left - h.left + ox + dw * PORT.x;
    port.y = r.top - h.top + oy + dh * PORT.y;
    port.ready = true;
    portGlow.style.transform = `translate3d(${port.x}px, ${port.y}px, 0)`;
  };

  let ticking = false;
  const runParallax = () => {
    ticking = false;
    const vh = window.innerHeight;
    if (!reduceMotion) {
      parallaxEls.forEach((el) => {
        const host = el.parentElement.getBoundingClientRect();
        if (host.bottom < -200 || host.top > vh + 200) return;
        const speed = parseFloat(el.dataset.parallax) || 0;
        const delta = (host.top + host.height / 2 - vh / 2) * -speed;
        el.style.transform = `translate3d(0, ${delta.toFixed(1)}px, 0)`;
      });
    }
    if (window.scrollY < vh * 1.2) updatePort();
  };
  const requestParallax = () => { if (!ticking) { ticking = true; requestAnimationFrame(runParallax); } };
  window.addEventListener('scroll', requestParallax, { passive: true });
  window.addEventListener('resize', requestParallax);
  if (!heroImg || heroImg.complete) runParallax(); else heroImg.addEventListener('load', runParallax);
  // keep the port glow locked while the hero image settles from its entrance zoom
  if (heroImg && !reduceMotion) {
    const settleUntil = performance.now() + 3200;
    const settle = () => { updatePort(); if (performance.now() < settleUntil) requestAnimationFrame(settle); };
    requestAnimationFrame(settle);
  }

  /* ---------- Shared canvas helper ---------- */
  const setupCanvas = (canvas) => {
    const ctx = canvas.getContext('2d');
    const state = { w: 0, h: 0, dpr: 1 };
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      state.dpr = Math.min(window.devicePixelRatio || 1, 2);
      state.w = rect.width; state.h = rect.height;
      canvas.width = Math.round(rect.width * state.dpr);
      canvas.height = Math.round(rect.height * state.dpr);
      ctx.setTransform(state.dpr, 0, 0, state.dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);
    return { ctx, state, resize };
  };

  const whenVisible = (el, onChange) => {
    new IntersectionObserver(([entry]) => onChange(entry.isIntersecting), { threshold: 0 }).observe(el);
  };

  /* ---------- Hero energy particles ---------- */
  const initHeroParticles = () => {
    const canvas = $('#heroCanvas');
    if (!canvas) return;
    const { ctx, state } = setupCanvas(canvas);
    const particles = [];
    const COUNT = window.innerWidth < 720 ? 46 : 80;
    const spawn = (p = {}) => {
      p.a = Math.random() * Math.PI * 2;
      p.r = 90 + Math.random() * Math.min(380, state.w * 0.32);
      p.v = 0.25 + Math.random() * 0.6;
      p.spin = (Math.random() < 0.5 ? -1 : 1) * (0.0015 + Math.random() * 0.003);
      p.size = Math.random() * 1.4 + 0.4;
      p.life = 0;
      p.lime = Math.random() < 0.55;
      return p;
    };
    for (let i = 0; i < COUNT; i++) { const p = spawn(); p.r *= Math.random(); p.r += 40; particles.push(p); }

    let running = false, raf = 0, t = 0;
    const draw = () => {
      ctx.clearRect(0, 0, state.w, state.h);
      if (!port.ready) return;
      const cx = port.x, cy = port.y;
      ctx.globalCompositeOperation = 'lighter';

      // slow orbital arcs
      for (let i = 0; i < 3; i++) {
        const rad = 70 + i * 46;
        const start = t * (0.0035 + i * 0.0015) * (i % 2 ? -1 : 1) + i * 2;
        ctx.beginPath();
        ctx.ellipse(cx, cy, rad * 1.25, rad, -0.35, start, start + 0.9 + i * 0.25);
        ctx.strokeStyle = `rgba(198,255,61,${0.16 - i * 0.04})`;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      particles.forEach((p) => {
        p.life += 1;
        p.r -= p.v;
        p.a += p.spin;
        if (p.r < 18) spawn(p);
        const x = cx + Math.cos(p.a) * p.r * 1.2;
        const y = cy + Math.sin(p.a) * p.r * 0.8;
        const fadeIn = Math.min(1, p.life / 40);
        const alpha = Math.min(1, (p.r - 18) / 60) * fadeIn * (p.lime ? 0.85 : 0.5);
        ctx.beginPath();
        ctx.arc(x, y, p.size, 0, Math.PI * 2);
        ctx.fillStyle = p.lime ? `rgba(198,255,61,${alpha})` : `rgba(235,238,245,${alpha})`;
        ctx.fill();
      });
      ctx.globalCompositeOperation = 'source-over';
    };
    const loop = () => { t++; draw(); if (running) raf = requestAnimationFrame(loop); };

    if (reduceMotion) {
      const once = () => { updatePort(); draw(); };
      heroImg.complete ? once() : heroImg.addEventListener('load', once);
      window.addEventListener('resize', once);
      return;
    }
    whenVisible(heroSection, (vis) => {
      if (vis && !running) { running = true; raf = requestAnimationFrame(loop); }
      else if (!vis) { running = false; cancelAnimationFrame(raf); }
    });
  };
  initHeroParticles();

  /* ---------- Charging ring (0% to 80% in 18 min) ---------- */
  const initChargingRing = () => {
    const wrap = $('#chargeVisual');
    if (!wrap) return;
    const fill = $('#ringFill'), pct = $('#ringPct'), time = $('#ringTime'), kw = $('#ringKw'), km = $('#ringKm');
    const C = 2 * Math.PI * 88;
    const TARGET = 80;
    // realistic DC curve: rises to peak, holds, then tapers
    const powerAt = (soc) => soc < 6 ? 120 + soc * 38 : soc < 52 ? 350 - (soc - 6) * 0.4 : Math.max(120, 332 - (soc - 52) * 7.2);
    const set = (p) => {
      const soc = TARGET * p;
      fill.style.strokeDashoffset = (C * (1 - soc / 100)).toFixed(2);
      pct.textContent = Math.round(soc);
      time.textContent = Math.round(18 * p);
      kw.textContent = p >= 1 ? 0 : Math.round(powerAt(soc));
      km.textContent = Math.round(soc * 5.1);
    };
    const finish = () => { set(1); kw.textContent = '350'; wrap.querySelector('.charge-readout div:nth-child(2) .muted').textContent = 'Peak'; };

    if (reduceMotion) { finish(); return; }
    set(0);
    let played = false;
    new IntersectionObserver(([entry], obs) => {
      if (!entry.isIntersecting || played) return;
      played = true; obs.disconnect();
      const start = performance.now() + 300, dur = 3600;
      const step = (now) => {
        const p = Math.max(0, Math.min(1, (now - start) / dur));
        const e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
        set(e);
        if (p < 1) requestAnimationFrame(step); else setTimeout(finish, 400);
      };
      requestAnimationFrame(step);
    }, { threshold: 0.45 }).observe(wrap);
  };
  initChargingRing();

  /* ---------- Energy cable visual ---------- */
  const initEnergyCable = () => {
    const canvas = $('#energyCanvas');
    if (!canvas) return;
    const { ctx, state } = setupCanvas(canvas);
    const STRANDS = 28;
    const SEG = 90;
    const strands = Array.from({ length: STRANDS }, (_, i) => ({
      o: (i / (STRANDS - 1)) * 2 - 1,
      phase: Math.random() * Math.PI * 2,
      freq: 2.2 + Math.random() * 2.4,
      lime: i % 5 === 2,
    }));
    const pulses = Array.from({ length: 22 }, () => ({
      s: Math.floor(Math.random() * STRANDS),
      u: Math.random(),
      v: 0.0018 + Math.random() * 0.0028,
      len: 0.05 + Math.random() * 0.07,
    }));
    const dust = Array.from({ length: 70 }, () => ({
      x: Math.random(), y: Math.random(), v: 0.00015 + Math.random() * 0.0004, r: Math.random() * 1.1 + 0.2, a: Math.random() * 0.35 + 0.05,
    }));

    const FOCUS = 0.7; // where the energy field converges into the cable
    const point = (st, u, t) => {
      const { w, h } = state;
      const mobile = w < 720;
      const x = -40 + u * (w + 80);
      const baseY = h * (mobile ? 0.36 : 0.42) + Math.sin(u * Math.PI * 1.2 + 0.4) * h * 0.06 - u * h * 0.04;
      const k = u < FOCUS ? Math.pow(1 - u / FOCUS, 1.7) : 0;
      const spread = k * h * (mobile ? 0.26 : 0.34) + (1 - k) * 5;
      const amp = k * h * 0.05 + 1.2;
      const y = baseY + st.o * spread + Math.sin(u * st.freq * Math.PI + t * 0.0009 + st.phase) * amp;
      return [x, y];
    };

    let running = false, raf = 0;
    const draw = (t) => {
      const { w, h } = state;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = 'lighter';

      // ambient gradient light at convergence
      const [fx, fy] = point(strands[STRANDS >> 1], FOCUS, t);
      const g = ctx.createRadialGradient(fx, fy, 0, fx, fy, Math.max(w, h) * 0.45);
      g.addColorStop(0, 'rgba(198,255,61,0.10)');
      g.addColorStop(0.3, 'rgba(198,255,61,0.03)');
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);

      // dust
      dust.forEach((d) => {
        d.x += d.v; if (d.x > 1) d.x = 0;
        ctx.beginPath();
        ctx.arc(d.x * w, d.y * h, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(220,225,235,${d.a * 0.5})`;
        ctx.fill();
      });

      // strands
      strands.forEach((st) => {
        ctx.beginPath();
        for (let i = 0; i <= SEG; i++) {
          const [x, y] = point(st, i / SEG, t);
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.strokeStyle = st.lime ? 'rgba(198,255,61,0.16)' : 'rgba(255,255,255,0.05)';
        ctx.lineWidth = st.lime ? 1 : 0.8;
        ctx.stroke();
      });

      // cable sheath glow beyond focus
      ctx.beginPath();
      for (let i = Math.floor(FOCUS * SEG); i <= SEG; i++) {
        const [x, y] = point(strands[STRANDS >> 1], i / SEG, t);
        i === Math.floor(FOCUS * SEG) ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.strokeStyle = 'rgba(198,255,61,0.07)';
      ctx.lineWidth = 28;
      ctx.lineCap = 'round';
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.08)';
      ctx.lineWidth = 12;
      ctx.stroke();

      // travelling pulses
      pulses.forEach((p) => {
        p.u += p.v * (p.u > FOCUS ? 1.8 : 1);
        if (p.u - p.len > 1) { p.u = 0; p.s = Math.floor(Math.random() * STRANDS); }
        const st = strands[p.s];
        const STEPS = 14;
        for (let k = 0; k < STEPS; k++) {
          const u0 = p.u - p.len * (k / STEPS), u1 = p.u - p.len * ((k + 1) / STEPS);
          if (u1 < 0) break;
          const [x0, y0] = point(st, u0, t), [x1, y1] = point(st, u1, t);
          const a = (1 - k / STEPS) * 0.9;
          ctx.beginPath();
          ctx.moveTo(x0, y0); ctx.lineTo(x1, y1);
          ctx.strokeStyle = `rgba(198,255,61,${a})`;
          ctx.lineWidth = 1.6;
          ctx.stroke();
        }
        const [hx, hy] = point(st, p.u, t);
        ctx.beginPath();
        ctx.arc(hx, hy, 1.8, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(240,255,210,0.95)';
        ctx.fill();
      });

      // convergence node
      ctx.beginPath();
      ctx.arc(fx, fy, 3, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(240,255,210,0.9)';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(fx, fy, 14 + Math.sin(t * 0.002) * 3, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(198,255,61,0.25)';
      ctx.lineWidth = 1;
      ctx.stroke();

      ctx.globalCompositeOperation = 'source-over';
    };

    if (reduceMotion) {
      draw(0);
      window.addEventListener('resize', () => draw(0));
      return;
    }
    const loop = (t) => { draw(t); if (running) raf = requestAnimationFrame(loop); };
    whenVisible(canvas, (vis) => {
      if (vis && !running) { running = true; raf = requestAnimationFrame(loop); }
      else if (!vis) { running = false; cancelAnimationFrame(raf); }
    });
  };
  initEnergyCable();
  /* ---------- Footer ---------- */
  {
    const top = $('.ft-top-btn');
    if (top) top.addEventListener('click', () => window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' }));
  }
}

/* ---------------------------------------------------------
   2. Station data
   --------------------------------------------------------- */
function initAvovoltStationData() {

  const S = (id, name, city, area, pin, format, kw, total, avail, price, hours = '24/7') =>
    ({ id, name, city, area, pin, format, kw, total, avail, price, hours });

  const STATIONS = [
    S('AV-BLR-001', 'AvoVolt Central', 'Bengaluru', 'MG Road', '560001', 'Ultra Hub', 350, 12, 8, 24),
    S('AV-BLR-014', 'Indiranagar Hub', 'Bengaluru', '100 Feet Road', '560038', 'City Point', 300, 8, 6, 24),
    S('AV-BLR-007', 'MG Road Plaza', 'Bengaluru', 'Brigade Road', '560025', 'City Point', 150, 10, 3, 23),
    S('AV-BLR-022', 'Koramangala Point', 'Bengaluru', '80 Feet Road', '560034', 'City Point', 150, 6, 0, 23),
    S('AV-BLR-031', 'Whitefield Tech Park', 'Bengaluru', 'ITPL Main Road', '560066', 'Ultra Hub', 350, 16, 11, 24),
    S('AV-BLR-040', 'Electronic City', 'Bengaluru', 'Phase 1', '560100', 'City Point', 300, 10, 1, 24),
    S('AV-BLR-055', 'Orion Mall', 'Bengaluru', 'Rajajinagar', '560055', 'Destination', 22, 14, 9, 16, '10:00–23:00'),
    S('AV-MYS-002', 'Mysuru Expressway', 'Mysuru', 'Ramanagara', '562159', 'Ultra Hub', 350, 12, 7, 24),
    S('AV-BOM-001', 'BKC Signature', 'Mumbai', 'Bandra Kurla Complex', '400051', 'Ultra Hub', 350, 20, 13, 26),
    S('AV-BOM-009', 'Lower Parel Point', 'Mumbai', 'Senapati Bapat Marg', '400013', 'City Point', 150, 8, 2, 25),
    S('AV-BOM-016', 'Taj Lands End', 'Mumbai', 'Bandstand, Bandra', '400050', 'Destination', 22, 10, 6, 18),
    S('AV-PNQ-004', 'Hinjewadi Gateway', 'Pune', 'Phase 2', '411057', 'City Point', 180, 10, 2, 24),
    S('AV-PNQ-011', 'Expressway Lonavala', 'Pune', 'Mumbai–Pune Expressway', '410401', 'Ultra Hub', 350, 16, 10, 24),
    S('AV-DEL-001', 'Aerocity Terminal', 'Delhi', 'IGI Airport', '110037', 'Ultra Hub', 350, 18, 12, 26),
    S('AV-DEL-008', 'Connaught Place', 'Delhi', 'Outer Circle', '110001', 'City Point', 150, 8, 0, 25, '06:00–24:00'),
    S('AV-DEL-015', 'DLF Cyber Hub', 'Delhi', 'Gurugram', '122002', 'City Point', 300, 10, 5, 25),
    S('AV-IXC-002', 'Zirakpur Highway Hub', 'Chandigarh', 'NH 5', '140603', 'Ultra Hub', 350, 12, 9, 24),
    S('AV-JAI-003', 'Jaipur Ring Road', 'Jaipur', 'Ajmer Road', '302026', 'Ultra Hub', 300, 10, 4, 23),
    S('AV-AMD-001', 'GIFT City', 'Ahmedabad', 'Gandhinagar', '382355', 'City Point', 300, 8, 6, 23),
    S('AV-AMD-006', 'SG Highway', 'Ahmedabad', 'Thaltej', '380054', 'Ultra Hub', 350, 14, 3, 24),
    S('AV-LKO-001', 'Shaheed Path', 'Lucknow', 'Gomti Nagar', '226010', 'City Point', 150, 6, 4, 22),
    S('AV-CCU-002', 'Salt Lake Sector V', 'Kolkata', 'Bidhannagar', '700091', 'City Point', 150, 8, 5, 22),
    S('AV-CCU-007', 'Kolkata Airport Hub', 'Kolkata', 'Jessore Road', '700052', 'Ultra Hub', 350, 12, 0, 24),
    S('AV-HYD-001', 'HITEC City', 'Hyderabad', 'Madhapur', '500081', 'Ultra Hub', 350, 14, 9, 24),
    S('AV-HYD-005', 'Jubilee Hills Lounge', 'Hyderabad', 'Road No. 36', '500033', 'Destination', 60, 6, 5, 21, '08:00–23:00'),
    S('AV-MAA-003', 'OMR Tech Corridor', 'Chennai', 'Sholinganallur', '600119', 'City Point', 150, 8, 0, 23),
    S('AV-MAA-009', 'ECR Beachfront', 'Chennai', 'East Coast Road', '600041', 'Ultra Hub', 300, 10, 7, 24),
    S('AV-COK-001', 'Kochi Marine Drive', 'Kochi', 'Ernakulam', '682031', 'City Point', 150, 6, 3, 22),
    S('AV-GOI-002', 'Panaji Riverside', 'Goa', 'Dayanand Bandodkar Marg', '403001', 'Destination', 60, 8, 6, 20, '07:00–24:00'),
  ];

  const connectorsOf = (s) => {
    if (s.format === 'Destination') return [{ type: 'Type 2', kind: `AC · ${s.kw} kW`, kw: s.kw, total: s.total, free: s.avail }];
    const ccsFree = Math.min(s.avail, s.total - 1);
    return [
      { type: 'CCS2', kind: `DC · ${s.kw} kW`, kw: s.kw, total: s.total - 1, free: ccsFree },
      { type: 'CHAdeMO', kind: 'DC · 50 kW', kw: 50, total: 1, free: s.avail - ccsFree },
    ];
  };

  const statusOf = (s) => {
    if (s.avail === 0) return { cls: 'busy', label: 'Occupied' };
    if (s.avail / s.total < 0.3) return { cls: 'limited', label: 'Limited' };
    return { cls: 'avail', label: 'Available' };
  };

  window.AvoVolt = Object.assign(window.AvoVolt || {}, {
    STATIONS,
    connectorsOf,
    statusOf,
    byId: (id) => STATIONS.find((s) => s.id === id),
  });
}

/* ---------------------------------------------------------
   3. Booking panel
   Any element with [data-book] opens it; add data-station="AV-…" to preselect a station.
   --------------------------------------------------------- */
function initAvovoltBooking() {

  const { STATIONS, connectorsOf, byId } = window.AvoVolt;
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const BOOKING_FEE = 49;
  const DAYS_AHEAD = 7;
  const fmtINR = (n) => '₹' + Math.round(n).toLocaleString('en-IN');
  const pad = (n) => String(n).padStart(2, '0');
  const toMin = (hhmm) => { const [h, m] = hhmm.split(':').map(Number); return h * 60 + m; };
  const toHHMM = (min) => `${pad(Math.floor(min / 60) % 24)}:${pad(min % 60)}`;
  const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

  /* ---------- availability model (deterministic, so the same slot is always full or free) ---------- */
  const hash = (str) => { let h = 2166136261; for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0) / 4294967295; };
  const openWindow = (s) => {
    if (s.hours === '24/7') return [6 * 60, 23 * 60 + 30];
    const [o, c] = s.hours.split('–');
    return [toMin(o), Math.min(toMin(c === '24:00' ? '23:59' : c), 23 * 60 + 59)];
  };
  const durationsFor = (s) => (s.format === 'Destination' ? [60, 120, 180, 240] : [30, 45, 60, 90]);

  const slotsFor = (s, date, duration) => {
    const [open, close] = openWindow(s);
    const now = new Date();
    const isToday = dayKey(date) === dayKey(now);
    const earliest = isToday ? Math.ceil((now.getHours() * 60 + now.getMinutes() + 30) / 30) * 30 : 0;
    const busyness = 0.18 + (1 - s.avail / s.total) * 0.45;
    const out = [];
    for (let m = Math.ceil(open / 30) * 30; m + duration <= close + 1; m += 30) {
      if (m < earliest) continue;
      out.push({ min: m, full: hash(`${s.id}|${dayKey(date)}|${m}`) < busyness });
    }
    return out;
  };

  const estimate = (s, conn, duration) => {
    const ac = conn.type === 'Type 2';
    // average delivered power is well below peak: cars taper as the battery fills (~60 kWh session ceiling)
    const avgKw = ac ? Math.min(conn.kw, 22) * 0.9 : Math.min(conn.kw, 110) * 0.7;
    const kwh = Math.min(60, avgKw * (duration / 60));
    return { kwh, energy: kwh * s.price, total: kwh * s.price + BOOKING_FEE };
  };

  /* ---------- state ---------- */
  const state = { station: null, date: null, slot: null, duration: 45, connector: null };
  let lastTrigger = null;

  /* ---------- markup ---------- */
  const cities = [...new Set(STATIONS.map((s) => s.city))].sort();
  const root = document.createElement('div');
  root.className = 'bk';
  root.id = 'booking';
  root.setAttribute('aria-hidden', 'true');
  root.innerHTML = `
    <div class="bk-scrim" data-bk-close></div>
    <aside class="bk-panel" id="book" role="dialog" aria-modal="true" aria-labelledby="bkTitle">
      <header class="bk-head">
        <div>
          <p class="mono-xs bk-kicker"><span class="state-dot" aria-hidden="true"></span>Reservation</p>
          <h2 class="bk-title" id="bkTitle">Book a charging spot</h2>
        </div>
        <button class="bk-close" type="button" data-bk-close aria-label="Close booking">
          <iconify-icon icon="lucide:x" aria-hidden="true"></iconify-icon>
        </button>
      </header>

      <form class="bk-body" id="bkForm" novalidate>
        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">01</span>Station</h3>
          <div class="bk-select">
            <label for="bkStation" class="visually-hidden">Station</label>
            <select id="bkStation">
              ${cities.map((c) => `<optgroup label="${c}">${STATIONS.filter((s) => s.city === c).map((s) => `<option value="${s.id}">${s.name}</option>`).join('')}</optgroup>`).join('')}
            </select>
            <iconify-icon icon="lucide:chevron-down" aria-hidden="true"></iconify-icon>
          </div>
          <p class="bk-meta" id="bkMeta"></p>
        </section>

        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">02</span>Date</h3>
          <div class="bk-dates" id="bkDates" role="radiogroup" aria-label="Date"></div>
        </section>

        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">03</span>Duration</h3>
          <div class="bk-seg" id="bkDurations" role="radiogroup" aria-label="Duration"></div>
        </section>

        <section class="bk-sec">
          <div class="bk-h-row">
            <h3 class="bk-h"><span class="mono-xs">04</span>Arrival time</h3>
            <span class="mono-xs muted" id="bkSlotCount"></span>
          </div>
          <div class="bk-slots" id="bkSlots" role="radiogroup" aria-label="Arrival time"></div>
          <p class="bk-error" id="bkSlotErr" hidden>Choose an arrival time.</p>
        </section>

        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">05</span>Connector</h3>
          <div class="bk-conns" id="bkConns" role="radiogroup" aria-label="Connector"></div>
        </section>

        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">06</span>Your details</h3>
          <div class="bk-fields">
            <label class="bk-field">
              <span class="mono-xs">Full name</span>
              <input type="text" id="bkName" autocomplete="name" placeholder="Aarav Sharma" />
              <em class="bk-error" hidden>Enter your name.</em>
            </label>
            <label class="bk-field">
              <span class="mono-xs">Mobile</span>
              <span class="bk-phone"><i>+91</i><input type="tel" id="bkPhone" autocomplete="tel-national" inputmode="numeric" maxlength="10" placeholder="98765 43210" /></span>
              <em class="bk-error" hidden>Enter a valid 10-digit mobile number.</em>
            </label>
            <label class="bk-field bk-field-wide">
              <span class="mono-xs">Email</span>
              <input type="email" id="bkEmail" autocomplete="email" placeholder="you@example.com" />
              <em class="bk-error" hidden>Enter a valid email address.</em>
            </label>
            <label class="bk-field bk-field-wide">
              <span class="mono-xs">Vehicle <small>(optional)</small></span>
              <input type="text" id="bkVehicle" placeholder="e.g. BMW i5, Tata Nexon EV" />
            </label>
          </div>
        </section>
        <p class="bk-error" id="bkSubmitError" role="alert" hidden></p>
      </form>

      <footer class="bk-foot" id="bkFoot">
        <div class="bk-sum">
          <span class="bk-sum-when" id="bkWhen">Select an arrival time</span>
          <span class="bk-sum-cost"><b id="bkCost">—</b><small id="bkCostNote"></small></span>
        </div>
      <button class="btn btn-primary bk-submit" type="submit" form="bkForm">Send booking request <span class="btn-arrow" aria-hidden="true"><iconify-icon icon="lucide:arrow-right"></iconify-icon></span></button>
      </footer>

      <div class="bk-done" id="bkDone" hidden tabindex="-1"></div>
    </aside>`;
  document.body.appendChild(root);

  const panel = $('.bk-panel', root);
  const form = $('#bkForm', root);
  const el = {
    station: $('#bkStation', root), meta: $('#bkMeta', root), dates: $('#bkDates', root),
    durations: $('#bkDurations', root), slots: $('#bkSlots', root), slotCount: $('#bkSlotCount', root),
    slotErr: $('#bkSlotErr', root), conns: $('#bkConns', root), name: $('#bkName', root),
    phone: $('#bkPhone', root), email: $('#bkEmail', root), vehicle: $('#bkVehicle', root), when: $('#bkWhen', root),
    cost: $('#bkCost', root), costNote: $('#bkCostNote', root), foot: $('#bkFoot', root), done: $('#bkDone', root),
  };

  /* ---------- render ---------- */
  const days = () => Array.from({ length: DAYS_AHEAD }, (_, i) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + i); return d; });
  const dayLabel = (d, i) => (i === 0 ? 'Today' : i === 1 ? 'Tomorrow' : d.toLocaleDateString('en-IN', { weekday: 'short' }));

  const renderMeta = () => {
    const s = state.station;
    el.meta.innerHTML = `<span>${s.area}</span><span>${s.kw} kW</span><span class="${s.avail ? 'accent' : 'busy'}">${s.avail}/${s.total} free now</span><span>₹${s.price}/kWh</span><span>${s.hours}</span>`;
  };

  const renderDates = () => {
    el.dates.innerHTML = days().map((d, i) => `
      <label class="bk-date">
        <input type="radio" name="bkDate" value="${dayKey(d)}" ${dayKey(d) === dayKey(state.date) ? 'checked' : ''} />
        <span><small>${dayLabel(d, i)}</small><b>${d.getDate()}</b><small>${d.toLocaleDateString('en-IN', { month: 'short' })}</small></span>
      </label>`).join('');
  };

  const renderDurations = () => {
    const opts = durationsFor(state.station);
    if (!opts.includes(state.duration)) state.duration = opts[1];
    el.durations.innerHTML = opts.map((m) => `
      <label class="bk-seg-opt">
        <input type="radio" name="bkDur" value="${m}" ${m === state.duration ? 'checked' : ''} />
        <span>${m < 60 ? `${m} min` : `${m / 60} hr${m > 60 ? 's' : ''}`}</span>
      </label>`).join('');
  };

  const renderSlots = () => {
    const slots = slotsFor(state.station, state.date, state.duration);
    if (state.slot !== null && !slots.some((x) => x.min === state.slot && !x.full)) state.slot = null;
    const free = slots.filter((x) => !x.full).length;
    el.slotCount.textContent = slots.length ? `${free} of ${slots.length} open` : '';
    el.slots.innerHTML = slots.length
      ? slots.map((x) => `
        <label class="bk-slot${x.full ? ' is-full' : ''}">
          <input type="radio" name="bkSlot" value="${x.min}" ${x.full ? 'disabled' : ''} ${x.min === state.slot ? 'checked' : ''} />
          <span>${toHHMM(x.min)}${x.full ? '<small>Full</small>' : ''}</span>
        </label>`).join('')
      : `<p class="bk-empty">No times left on this day. Pick another date.</p>`;
  };

  const renderConns = () => {
    const list = connectorsOf(state.station);
    if (!list.some((c) => c.type === state.connector)) state.connector = (list.find((c) => c.free > 0) || list[0]).type;
    el.conns.innerHTML = list.map((c) => `
      <label class="bk-conn">
        <input type="radio" name="bkConn" value="${c.type}" ${c.type === state.connector ? 'checked' : ''} />
        <span><b>${c.type}</b><small>${c.kind}</small><em class="${c.free ? 'accent' : 'busy'}">${c.free}/${c.total} free now</em></span>
      </label>`).join('');
  };

  const renderSummary = () => {
    const s = state.station;
    const conn = connectorsOf(s).find((c) => c.type === state.connector);
    const est = estimate(s, conn, state.duration);
    const dateTxt = state.date.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' });
    el.when.textContent = state.slot === null
      ? `${dateTxt} · select an arrival time`
      : `${dateTxt} · ${toHHMM(state.slot)} · ${state.duration} min`;
    el.cost.textContent = `≈ ${fmtINR(est.total)}`;
    el.costNote.textContent = `~${Math.round(est.kwh)} kWh + ${fmtINR(BOOKING_FEE)} booking fee`;
  };

  const renderAll = () => { renderMeta(); renderDates(); renderDurations(); renderSlots(); renderConns(); renderSummary(); };

  /* ---------- form events ---------- */
  el.station.addEventListener('change', () => { state.station = byId(el.station.value); state.slot = null; renderAll(); });
  el.dates.addEventListener('change', (e) => { state.date = new Date(`${e.target.value}T00:00:00`); renderSlots(); renderSummary(); });
  el.durations.addEventListener('change', (e) => { state.duration = Number(e.target.value); renderSlots(); renderSummary(); });
  el.slots.addEventListener('change', (e) => { state.slot = Number(e.target.value); el.slotErr.hidden = true; renderSummary(); });
  el.conns.addEventListener('change', (e) => { state.connector = e.target.value; renderSummary(); });
  el.phone.addEventListener('input', () => { el.phone.value = el.phone.value.replace(/\D/g, '').slice(0, 10); });
  [el.name, el.phone, el.email].forEach((input) => input.addEventListener('input', () => {
    input.closest('.bk-field').classList.remove('has-error');
    $('.bk-error', input.closest('.bk-field')).hidden = true;
  }));

  const fieldError = (input, bad) => {
    const f = input.closest('.bk-field');
    f.classList.toggle('has-error', bad);
    $('.bk-error', f).hidden = !bad;
    return bad;
  };

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const errs = [
      state.slot === null && (el.slotErr.hidden = false, el.slots),
      fieldError(el.name, el.name.value.trim().length < 2) && el.name,
      fieldError(el.phone, !/^[6-9]\d{9}$/.test(el.phone.value)) && el.phone,
      fieldError(el.email, !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(el.email.value.trim())) && el.email,
    ].filter(Boolean);
    if (errs.length) {
      const first = errs[0];
      first.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' });
      if (first.focus && first.tagName === 'INPUT') first.focus({ preventScroll: true });
      return;
    }
    confirm();
  });

  /* ---------- confirmation ---------- */
  const makeRef = () => 'AVB-' + Array.from({ length: 6 }, () => 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'[Math.floor(Math.random() * 32)]).join('');

  const icsFor = (b) => {
    const d = (date, min) => `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}T${pad(Math.floor(min / 60))}${pad(min % 60)}00`;
    const stamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+/, '');
    return [
      'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//AvoVolt//Booking//EN', 'BEGIN:VEVENT',
      `UID:${b.ref}@avovolt`, `DTSTAMP:${stamp}`,
      `DTSTART:${d(b.date, b.slot)}`, `DTEND:${d(b.date, b.slot + b.duration)}`,
      `SUMMARY:AvoVolt charging · ${b.station.name}`,
      `LOCATION:${b.station.name}\\, ${b.station.area}\\, ${b.station.city} ${b.station.pin}`,
      `DESCRIPTION:Request ${b.ref} · ${b.connector} · no bay is reserved`,
      'END:VEVENT', 'END:VCALENDAR',
    ].join('\r\n');
  };

  const calLinks = (b) => {
    const s = b.station;
    const ymd = `${b.date.getFullYear()}-${pad(b.date.getMonth() + 1)}-${pad(b.date.getDate())}`;
    const iso = (min) => `${ymd}T${pad(Math.floor(min / 60))}:${pad(min % 60)}:00`;
    const compact = (min) => iso(min).replace(/[-:]/g, '');
    const title = `Planned AvoVolt charge · ${s.name}`;
    const where = `${s.name}, ${s.area}, ${s.city} ${s.pin}`;
    const about = `Request ${b.ref} · ${b.connector}. No station slot is reserved.`;
    const q = (o) => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&');
    return {
      google: 'https://calendar.google.com/calendar/render?' + q({ action: 'TEMPLATE', text: title, dates: `${compact(b.slot)}/${compact(b.slot + b.duration)}`, details: about, location: where, ctz: 'Asia/Kolkata' }),
      outlook: 'https://outlook.live.com/calendar/0/deeplink/compose?' + q({ path: '/calendar/action/compose', rru: 'addevent', subject: title, startdt: iso(b.slot), enddt: iso(b.slot + b.duration), body: about, location: where }),
      // a data: URL works in more browsers than a blob download (incl. iOS Safari, which opens it in Calendar)
      ics: 'data:text/calendar;charset=utf-8,' + encodeURIComponent(icsFor(b)),
    };
  };

  const confirm = async () => {
    const s = state.station;
    const conn = connectorsOf(s).find((c) => c.type === state.connector);
    const est = estimate(s, conn, state.duration);
    const b = { ref: makeRef(), station: s, date: state.date, slot: state.slot, duration: state.duration, connector: state.connector, est, name: el.name.value.trim(), phone: el.phone.value.trim(), email: el.email.value.trim(), vehicle: el.vehicle.value.trim() };
    const submit = $('.bk-submit', root);
    submit.disabled = true;
    const submitError = $('#bkSubmitError', root);
    submitError.hidden = true;
    try {
      const result = await rpc('/avovolt/lead', { values: {
        kind: 'booking', name: b.name, phone: b.phone, email: b.email, vehicle: b.vehicle,
        reference: b.ref, station: s.name, station_id: s.id, city: s.city, area: s.area, pin: s.pin,
        arrival: dayKey(b.date), time: toHHMM(b.slot), duration: String(b.duration),
        connector: b.connector, connector_kind: conn.kind, connector_kw: String(conn.kw),
        estimated_kwh: String(est.kwh), energy_rate: String(s.price),
        booking_fee: String(BOOKING_FEE), estimated_total: String(est.total),
      } });
      if (!result?.success) throw new Error(result?.error || 'Could not save your request. Please try again.');
    } catch (error) {
      submitError.textContent = error.message || 'Could not save your request. Please try again.';
      submitError.hidden = false;
      submit.disabled = false;
      return;
    }
    submit.disabled = false;
    const dateTxt = b.date.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
    const cal = calLinks(b);

    el.done.innerHTML = `
      <div class="bk-done-inner">
        <svg class="bk-check" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" /><path d="M20 33l8 8 16-17" /></svg>
        <p class="mono-xs bk-kicker">Request received</p>
        <h3 class="bk-done-title">Thanks, ${b.name.split(' ')[0]}.</h3>
        <p class="bk-done-sub">Your charging request has been sent to our team. No bay has been reserved and no payment has been collected.</p>

        <dl class="bk-receipt">
          <div><dt class="mono-xs">Request reference</dt><dd class="bk-ref">${b.ref}</dd></div>
          <div><dt class="mono-xs">Station</dt><dd>${s.name}<small>${s.area}, ${s.city}</small></dd></div>
          <div><dt class="mono-xs">Arrival</dt><dd>${toHHMM(b.slot)}<small>${dateTxt}</small></dd></div>
          <div><dt class="mono-xs">Duration</dt><dd>${b.duration} min<small>${b.connector} · ${conn.kind}</small></dd></div>
          <div><dt class="mono-xs">Estimated cost</dt><dd>${fmtINR(est.total)}<small>~${Math.round(est.kwh)} kWh at ₹${s.price}/kWh + ${fmtINR(BOOKING_FEE)} fee</small></dd></div>
        </dl>
      </div>
      <div class="bk-done-actions">
        <div class="bk-cal">
          <button class="btn btn-outline" type="button" id="bkIcs" aria-haspopup="true" aria-expanded="false" aria-controls="bkCalMenu">Add to calendar</button>
          <div class="bk-cal-menu" id="bkCalMenu" hidden>
            <a href="${cal.google}" target="_blank" rel="noopener"><iconify-icon icon="simple-icons:googlecalendar" aria-hidden="true"></iconify-icon>Google Calendar</a>
            <a href="${cal.outlook}" target="_blank" rel="noopener"><iconify-icon icon="simple-icons:microsoftoutlook" aria-hidden="true"></iconify-icon>Outlook</a>
            <a href="${cal.ics}" download="AvoVolt-${b.ref}.ics"><iconify-icon icon="lucide:download" aria-hidden="true"></iconify-icon>Apple / other (.ics)</a>
          </div>
        </div>
        <a class="btn btn-outline" href="/locations?station=${encodeURIComponent(s.id)}">View station</a>
        <button class="btn btn-primary" type="button" data-bk-close>Done</button>
      </div>`;
    // "Add to calendar" menu
    const calBtn = $('#bkIcs', root), calMenu = $('#bkCalMenu', root);
    const setCal = (open) => { calMenu.hidden = !open; calBtn.setAttribute('aria-expanded', String(open)); };
    calBtn.addEventListener('click', (e) => { e.stopPropagation(); setCal(calMenu.hidden); if (!calMenu.hidden) $('a', calMenu).focus(); });
    calMenu.addEventListener('click', () => setCal(false));
    el.done.addEventListener('click', (e) => { if (!e.target.closest('.bk-cal')) setCal(false); });
    calMenu.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); setCal(false); calBtn.focus(); } });

    form.hidden = true; el.foot.hidden = true; el.done.hidden = false;
    el.done.focus();
  };

  /* ---------- open / close ---------- */
  const reset = (stationId) => {
    form.hidden = false; el.foot.hidden = false; el.done.hidden = true; el.done.innerHTML = '';
    $('#bkSubmitError', root).hidden = true;
    form.reset();
    $$('.bk-field', root).forEach((f) => f.classList.remove('has-error'));
    $$('.bk-error', root).forEach((x) => { x.hidden = true; });
    state.station = byId(stationId) || state.station || STATIONS[0];
    el.station.value = state.station.id;
    state.slot = null;
    state.date = days()[0];
    if (!slotsFor(state.station, state.date, 30).some((x) => !x.full)) state.date = days()[1]; // nothing left today
    renderAll();
    form.scrollTop = 0;
  };

  const open = (stationId, trigger) => {
    lastTrigger = trigger || document.activeElement;
    reset(stationId);
    root.setAttribute('aria-hidden', 'false');
    root.classList.add('is-open');
    document.body.classList.add('bk-lock');
    setTimeout(() => el.station.focus({ preventScroll: true }), reduceMotion ? 0 : 350);
  };

  const close = () => {
    if (!root.classList.contains('is-open')) return;
    root.classList.remove('is-open');
    root.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('bk-lock');
    if (location.hash === '#book') history.replaceState(null, '', location.pathname + location.search);
    if (lastTrigger && lastTrigger.focus) lastTrigger.focus({ preventScroll: true });
  };

  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-book]');
    if (t) { e.preventDefault(); open(t.dataset.station, t); return; }
    if (e.target.closest('[data-bk-close]')) close();
  });

  document.addEventListener('keydown', (e) => {
    if (!root.classList.contains('is-open')) return;
    if (e.key === 'Escape') {
      e.stopPropagation();
      const menu = $('#bkCalMenu', root);
      if (menu && !menu.hidden) { menu.hidden = true; $('#bkIcs', root).setAttribute('aria-expanded', 'false'); $('#bkIcs', root).focus(); return; }
      close(); return;
    }
    if (e.key === 'Tab') { // keep focus inside the dialog
      const f = $$('button, [href], input:not([disabled]), select, [tabindex]:not([tabindex="-1"])', panel).filter((n) => n.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  }, true);

  // deep link: page.html#book or ?book=AV-…
  const qp = new URLSearchParams(location.search).get('book');
  if (location.hash === '#book' || qp) open(qp && byId(qp.toUpperCase()) ? qp.toUpperCase() : undefined);

  window.AvoVolt.openBooking = open;
}

// Provide station data before the locations interaction starts.
initAvovoltStationData();

class AvovoltThemeInteraction extends Interaction {
  // Public interactions are searched inside #wrapwrap, so body never matches.
  static selector = "#wrapwrap";

  start() {
    initSharedSiteInteractions();
    initAvovoltBooking();
  }
}

registry.category("public.interactions").add(
  "theme_avovolt.main",
  AvovoltThemeInteraction
);
