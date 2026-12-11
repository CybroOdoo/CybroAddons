import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/* ---------- Side rail: active indicator ---------- */
function initRail(listen) {
    const rail = document.querySelector('.side-rail');
    if (!rail) return;

    const list = rail.querySelector('.rail-list');
    const links = Array.prototype.slice.call(rail.querySelectorAll('.rail-link'));
    const active = rail.querySelector('.rail-link.is-active');
    const activeIndex = links.indexOf(active);
    if (list) list.classList.toggle('no-active', !active);

    function moveTo(link) {
        if (!link || !list) return;
        const item = link.parentElement;
        list.style.setProperty('--ind-x', item.offsetLeft + 'px');
        list.style.setProperty('--ind-y', item.offsetTop + 'px');
    }

    if (active) {
        moveTo(active);
        if (activeIndex >= 0) {
            sessionStorage.setItem('bh-rail-index', activeIndex);
        }
    } else {
        const prev = parseInt(sessionStorage.getItem('bh-rail-index'), 10);
        if (!isNaN(prev) && links[prev]) {
            moveTo(links[prev]);
        }
    }

    requestAnimationFrame(() => {
        requestAnimationFrame(() => {
            rail.classList.add('is-ready');
            if (active) moveTo(active);
        });
    });

    listen(window, 'resize', () => { if (active) moveTo(active); });
}

/* ---------- Desktop: collapsible sidebar ---------- */
function initRailCollapse(listen) {
    const btn = document.querySelector('.rail-toggle');
    const rail = document.querySelector('.side-rail');
    if (!btn || !rail) return;

    const root = document.documentElement;
    const desktop = window.matchMedia('(min-width: 1025px)');
    const parts = rail.querySelectorAll('.rail-logo, .rail-list, .rail-foot');

    function apply(collapsed) {
        const hidden = collapsed && desktop.matches;
        root.classList.toggle('rail-collapsed', collapsed);
        btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
        btn.setAttribute('aria-label', collapsed ? 'Show sidebar' : 'Hide sidebar');
        btn.title = (collapsed ? 'Show sidebar' : 'Hide sidebar') + ' ( [ )';
        parts.forEach((el) => { el.inert = hidden; });
    }

    function toggle() {
        const collapsed = !root.classList.contains('rail-collapsed');
        apply(collapsed);
        try { localStorage.setItem('bh-rail-collapsed', collapsed ? '1' : '0'); } catch (e) {}
    }

    listen(btn, 'click', toggle);

    listen(document, 'keydown', (e) => {
        if (e.key !== '[' || e.ctrlKey || e.metaKey || e.altKey || !desktop.matches) return;
        const t = e.target;
        if (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
        toggle();
    });

    try {
        const saved = localStorage.getItem('bh-rail-collapsed');
        if (saved === '1') apply(true);
    } catch (e) {}

    function sync() { apply(root.classList.contains('rail-collapsed')); }
    listen(desktop, 'change', sync);
    sync();
}

/* ---------- Tablet: hamburger opens the rail as a drawer ---------- */
function initMenuButton(listen) {
    const btn = document.querySelector('.menu-btn');
    const rail = document.querySelector('.side-rail');
    const backdrop = document.querySelector('.nav-backdrop');
    if (!btn || !rail) return;

    const root = document.documentElement;
    const tablet = window.matchMedia('(min-width: 721px) and (max-width: 1024px)');

    function setOpen(open) {
        root.classList.toggle('nav-open', open);
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
        btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
        rail.inert = tablet.matches && !open;
        if (open) {
            const first = rail.querySelector('.rail-link.is-active') || rail.querySelector('.rail-link');
            if (first) setTimeout(() => first.focus({ preventScroll: true }), 300);
        }
    }

    listen(btn, 'click', () => {
        const open = !root.classList.contains('nav-open');
        setOpen(open);
        if (!open) btn.focus();
    });

    if (backdrop) listen(backdrop, 'click', () => setOpen(false));

    listen(document, 'keydown', (e) => {
        if (e.key === 'Escape' && root.classList.contains('nav-open')) {
            setOpen(false);
            btn.focus();
        }
    });

    rail.querySelectorAll('a').forEach((a) => {
        listen(a, 'click', () => { if (tablet.matches) setOpen(false); });
    });

    function sync() { setOpen(false); }
    listen(tablet, 'change', sync);
    rail.inert = tablet.matches;
}

/* ---------- Scroll reveal & animations ---------- */
function initMotion(listen) {
    // Do not rewrite heading/text nodes while Website Builder is editing the page.
    // The editor needs the original DOM structure for reliable snippet selection
    // and its edit/move/delete controls.
    if (document.body.classList.contains("editor_enable")) return;

    const root = document.documentElement;
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const canAnimate = !reduceMotion && 'IntersectionObserver' in window;

    // Match the original Bake House motion system: split headings, fade copy,
    // reveal image frames, and stagger product/feature cards.
    const SPLIT = '.hero-title, .page-hero-title, .gallery-title, .section-title, .cta-title, .banner-title, .spec-title, .timeline-year, .footer-display';
    const FADE = [
        '.eyebrow', '.lead', '.contact-hero-text', '.visit-address', '.faq-intro',
        '.section-intro', '.hero-text', '.page-hero-text', '.breadcrumb',
        '.hero-actions', '.cta-text', '.cta-actions', '.products-footer',
        '.banner-inner > .btn', '.about-content > p', '.about-content > .text-link',
        '.about-points', '.split-content > p', '.timeline-title', '.timeline-text',
        '.spec-num', '.spec-price', '.spec-text', '.check-list li',
        '.spec-row .text-link'
    ].join(', ');
    const IMAGES = '.product-media, .about-figure, .split-figure, .timeline-media, .spec-figure';
    const CARDS = '.product, .feature';

    document.querySelectorAll(CARDS).forEach((el) => {
        if (!el.hasAttribute('data-reveal')) el.setAttribute('data-reveal', '');
    });

    if (!canAnimate) {
        document.querySelectorAll('[data-reveal]').forEach((el) => el.classList.add('is-visible'));
        return;
    }

    root.classList.add('motion');

    function claim(el) {
        el.classList.remove('reveal-up', 'reveal-fade', 'delay-1', 'delay-2', 'delay-3', 'delay-4');
        return el;
    }

    // Split heading text into individually masked words. Preserve nested
    // inline elements (such as <em>) and explicit line breaks.
    function splitWords(el) {
        if (el.classList.contains('m-split')) return;
        el.setAttribute('aria-label', el.textContent.replace(/\s+/g, ' ').trim());
        let index = 0;

        (function walk(node) {
            Array.from(node.childNodes).forEach((child) => {
                if (child.nodeType === Node.TEXT_NODE) {
                    const fragment = document.createDocumentFragment();
                    child.textContent.split(/(\s+)/).forEach((part) => {
                        if (!part) return;
                        if (/^\s+$/.test(part)) {
                            fragment.appendChild(document.createTextNode(' '));
                            return;
                        }
                        const word = document.createElement('span');
                        const inner = document.createElement('span');
                        word.className = 'w';
                        inner.className = 'wi';
                        inner.style.setProperty('--wi', index++);
                        inner.textContent = part;
                        word.appendChild(inner);
                        fragment.appendChild(word);
                    });
                    node.replaceChild(fragment, child);
                } else if (child.nodeType === Node.ELEMENT_NODE && child.tagName !== 'BR') {
                    walk(child);
                }
            });
        })(el);

        Array.from(el.children).forEach((child) => child.setAttribute('aria-hidden', 'true'));
        el.classList.add('m-split');
    }

    document.querySelectorAll(SPLIT).forEach((el) => splitWords(claim(el)));
    document.querySelectorAll(FADE).forEach((el) => {
        if (!el.closest('.m-split')) claim(el).classList.add('m-fade');
    });
    document.querySelectorAll(IMAGES).forEach((el) => el.classList.add('m-img'));

    const targets = Array.from(document.querySelectorAll('.m-split, .m-fade, [data-reveal]'));
    const imageWatch = [];
    document.querySelectorAll('.m-img').forEach((figure) => {
        const parent = figure.parentElement;
        if (parent && !imageWatch.includes(parent)) imageWatch.push(parent);
    });

    if (!targets.length && !imageWatch.length) return;

    function reveal(el, index) {
        el.style.setProperty('--d', `${Math.min(index * 0.09, 0.6)}s`);
        el.classList.add(el.hasAttribute('data-reveal') ? 'is-visible' : 'is-in');
    }

    const pending = targets.concat(imageWatch.filter((parent) => !targets.includes(parent)));
    let io;

    function handle(watched) {
        const batch = [];
        watched.forEach((el) => {
            const index = pending.indexOf(el);
            if (index === -1) return;
            pending.splice(index, 1);
            io.unobserve(el);

            if (imageWatch.includes(el)) {
                Array.from(el.children).forEach((child) => {
                    if (child.classList.contains('m-img')) batch.push(child);
                });
                if (targets.includes(el)) batch.push(el);
            } else {
                batch.push(el);
            }
        });

        batch.sort((a, b) => {
            if (a === b) return 0;
            return a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
        });
        batch.forEach((el, index) => reveal(el, index));
    }

    io = new IntersectionObserver((entries) => {
        handle(entries.filter((entry) => entry.isIntersecting).map((entry) => entry.target));
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.15 });

    pending.forEach((el) => io.observe(el));

    function catchUp() {
        if (!pending.length) return;
        const line = window.innerHeight * 0.92;
        handle(pending.filter((el) => el.getBoundingClientRect().top < line));
    }

    // Parallax is applied to the same image frames and banner background as
    // the reference implementation.
    const parallax = Array.from(document.querySelectorAll('.m-img, .banner-bg'));
    let ticking = false;

    function update() {
        ticking = false;
        const viewportHeight = window.innerHeight;
        root.style.setProperty('--scroll-y', Math.min(window.scrollY, viewportHeight * 1.2).toFixed(1));
        catchUp();

        parallax.forEach((el) => {
            const rect = el.getBoundingClientRect();
            if (rect.bottom < -100 || rect.top > viewportHeight + 100) return;
            const progress = (rect.top + rect.height / 2 - viewportHeight / 2) /
                (viewportHeight / 2 + rect.height / 2);
            el.style.setProperty('--p', Math.max(-1, Math.min(1, progress)).toFixed(3));
        });
    }

    listen(window, 'scroll', () => {
        if (!ticking) {
            ticking = true;
            requestAnimationFrame(update);
        }
    }, { passive: true });
    listen(window, 'resize', update);
    update();
}

/* ---------- Story timeline: line progress ---------- */
function initTimeline(listen) {
    const timeline = document.querySelector('.timeline');
    if (!timeline) return;

    let ticking = false;
    function update() {
        ticking = false;
        const rect = timeline.getBoundingClientRect();
        const start = window.innerHeight * 0.6;
        const progress = (start - rect.top) / rect.height;
        timeline.style.setProperty('--line', Math.max(0, Math.min(progress, 1)));
    }

    listen(window, 'scroll', () => {
        if (!ticking) { ticking = true; requestAnimationFrame(update); }
    }, { passive: true });
    update();
}

/* ---------- Animated number counters ---------- */
function initCounters() {
    const counters = document.querySelectorAll('[data-count]');
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!counters.length || !('IntersectionObserver' in window)) return;

    function run(el) {
        const target = parseFloat(el.getAttribute('data-count'));
        const suffix = el.getAttribute('data-suffix') || '';
        if (reduceMotion) { el.textContent = target.toLocaleString() + suffix; return; }

        const duration = 1600;
        let startTime = null;
        function step(now) {
            if (!startTime) startTime = now;
            const t = Math.min((now - startTime) / duration, 1);
            const eased = 1 - Math.pow(1 - t, 3);
            el.textContent = Math.round(target * eased).toLocaleString() + suffix;
            if (t < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
    }

    const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) { run(entry.target); io.unobserve(entry.target); }
        });
    }, { threshold: 0.4 });

    counters.forEach((el) => io.observe(el));
}

/* ---------- Live "open now" status & today's hours ---------- */
function initOpenStatus() {
    const hours = { 0: [8, 14], 1: [7, 18], 2: [7, 18], 3: [7, 18], 4: [7, 18], 5: [7, 18], 6: [7, 17] };
    const now = new Date();
    const day = now.getDay();
    const today = hours[day];
    const h = now.getHours() + now.getMinutes() / 60;
    const open = h >= today[0] && h < today[1];
    const next = hours[(day + (h >= today[1] ? 1 : 0)) % 7][0];
    const label = open ? 'Open now · until ' + today[1] + ':00' : 'Closed · opens ' + next + ':00';

    document.querySelectorAll('.js-open-status').forEach((el) => {
        el.textContent = label;
        el.classList.toggle('is-closed', !open);
    });

    document.querySelectorAll('.js-today-hours').forEach((el) => {
        el.textContent = today[0] + ':00 – ' + today[1] + ':00';
    });

    document.querySelectorAll('.hours-table [data-days]').forEach((row) => {
        const days = row.getAttribute('data-days').split(',');
        row.classList.toggle('is-today', days.indexOf(String(day)) !== -1);
    });
}

/* ---------- FAQ: only one open at a time ---------- */
function initFaq(listen) {
    document.querySelectorAll('.faq').forEach((faq) => {
        const items = Array.prototype.slice.call(faq.querySelectorAll('details'));
        items.forEach((item) => {
            listen(item, 'toggle', () => {
                if (!item.open) return;
                items.forEach((other) => {
                    if (other !== item && other.open) other.open = false;
                });
            });
        });
    });
}

/* ---------- Footer year ---------- */
function initYear() {
    document.querySelectorAll('.js-year').forEach((el) => {
        el.textContent = new Date().getFullYear();
    });
}

/**
 * Standard Odoo 19 Theme Interaction attached to #wrapwrap
 */
export class BakehouseTheme extends Interaction {
    static selector = "#wrapwrap";

    start() {
        const listen = (target, event, handler, options) =>
            this.addListener(target, `${event}.noUpdate`, handler, options);
        initRail(listen);
        initMenuButton(listen);
        initRailCollapse(listen);
        initMotion(listen);
        initTimeline(listen);
        initCounters();
        initOpenStatus();
        initFaq(listen);
        initYear();
        this._hydrateFeaturedProducts();
        // Menu filtering is initialized by the dedicated
        // BakehouseMenuFilter public interaction. Do not initialize it twice.
    }

    async _hydrateFeaturedProducts() {
        if (document.body.classList.contains("editor_enable")) {
            return;
        }
        const grids = document.querySelectorAll(".s_bakehouse_product_grid .product-grid");
        if (!grids.length) {
            return;
        }
        try {
            const data = await rpc("/bakehouse/featured-products", {});
            const products = data && data.products;
            if (!products || !products.length) {
                return;
            }
            grids.forEach((grid) => {
                const fragment = document.createDocumentFragment();
                products.forEach((prod, index) => {
                    const li = document.createElement("li");
                    li.className = "product";

                    const article = document.createElement("article");
                    const figure = document.createElement("figure");
                    figure.className = "product-media";

                    const imgLink = document.createElement("a");
                    imgLink.href = prod.url;
                    const img = document.createElement("img");
                    img.src = prod.image_url;
                    img.alt = prod.name;
                    img.width = 900;
                    img.height = 1125;
                    img.loading = "lazy";
                    imgLink.appendChild(img);

                    const idxSpan = document.createElement("span");
                    idxSpan.className = "product-index";
                    idxSpan.setAttribute("aria-hidden", "true");
                    idxSpan.textContent = String(index + 1).padStart(2, "0");

                    figure.appendChild(imgLink);
                    figure.appendChild(idxSpan);

                    const body = document.createElement("div");
                    body.className = "product-body";

                    const line = document.createElement("div");
                    line.className = "product-line";

                    const title = document.createElement("h3");
                    title.className = "product-name";
                    const titleLink = document.createElement("a");
                    titleLink.href = prod.url;
                    titleLink.className = "text-reset text-decoration-none";
                    titleLink.textContent = prod.name;
                    title.appendChild(titleLink);

                    const price = document.createElement("p");
                    price.className = "product-price";
                    const hiddenPrice = document.createElement("span");
                    hiddenPrice.className = "visually-hidden";
                    hiddenPrice.textContent = "Price: ";
                    price.appendChild(hiddenPrice);
                    price.appendChild(document.createTextNode(prod.price));

                    line.appendChild(title);
                    line.appendChild(price);

                    const desc = document.createElement("p");
                    desc.className = "product-desc";
                    desc.textContent = prod.description || "";

                    body.appendChild(line);
                    body.appendChild(desc);

                    if (prod.categories && prod.categories.length) {
                        const catList = document.createElement("ul");
                        catList.className = "menu-meta menu-categories";
                        catList.setAttribute("aria-label", "Product categories");
                        prod.categories.forEach((catName) => {
                            const catLi = document.createElement("li");
                            catLi.textContent = catName;
                            catList.appendChild(catLi);
                        });
                        body.appendChild(catList);
                    }

                    article.appendChild(figure);
                    article.appendChild(body);
                    li.appendChild(article);
                    fragment.appendChild(li);
                });
                grid.replaceChildren(fragment);
            });
        } catch {
            // Keep static preview cards if the lookup fails.
        }
    }
}

registry
    .category("public.interactions")
    .add("theme_bakehouse.theme", BakehouseTheme);
