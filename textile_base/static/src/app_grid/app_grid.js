import { Component, onMounted, onPatched, onWillDestroy, onWillPatch, proxy, signal, useEffect, useListener } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { WebClient } from "@web/webclient/webclient";

const APPS_PER_ROW = 6;
const GRID_COLUMNS = 9;
// How many grid columns the top row is shifted right compared to the lowest one.
const MAX_SHIFT_COLS = GRID_COLUMNS - APPS_PER_ROW;
// Rows shown at a time; more rows are reached by scrolling, which starts the
// roller animation (top row wraps away over the top roller, the next row
// unrolls into view from the bottom roller).
const VISIBLE_ROWS = 4;
// With more rows than VISIBLE_ROWS the list loops endlessly, like a band of
// fabric. Looping needs this many distinct row elements (the window plus the
// rows curling around both rollers); fewer rows are rendered more than once.
const LOOP_MIN_RENDERED_ROWS = VISIBLE_ROWS + 3;
// The slanted, rolling layout only applies from the "lg" breakpoint up.
const LARGE_SCREEN_QUERY = "(min-width: 992px)";
// With this OS/browser setting on, rows fade instead of bending in 3D and the
// opening/search animations are skipped.
const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";

// Roller (cloth beam) radius, as a fraction of the row height.
const ROLLER_RADIUS_RATIO = 0.3;
const ROLLER_PERSPECTIVE = 700;
// A row touching a roller is cut into this many horizontal strips; each strip
// is placed on the roller curve on its own, so the icons visibly bend.
const STRIP_COUNT = 22;
// Strips fade between these wrap angles (radians) while going around a roller.
const FADE_START = 0.9;
const FADE_END = 1.7;
const MAX_WRAP = Math.PI * 0.6;
// Darkest shade put on the part of an icon that is on the roller.
const SHADE_MAX = 0.35;
// A row stops taking clicks once this share of it has curled away.
const BLOCK_CLICKS_BENT_SHARE = 0.4;

// Time constant of the eased glide towards the scroll target (ms).
const SCROLL_EASE_MS = 90;
// Once the wheel is idle this long, settle on the nearest whole row.
const WHEEL_SETTLE_DELAY = 140;
const WHEEL_LINE_PX = 33;
// How far a touch flick carries on, as velocity (px/ms) × this many ms.
const TOUCH_MOMENTUM_MS = 220;
// Opening: the visible rows feed in through the bottom roller, like fabric.
const INTRO_MS = 620;
// Search: tiles that stay visible slide to their new place, new ones fade in.
const SEARCH_MOVE_MS = 250;
const SEARCH_FADE_MS = 200;
const SEARCH_EASING = "cubic-bezier(0.2, 0.7, 0.2, 1)";

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const smoothstep = (edge0, edge1, value) => {
    const t = clamp((value - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
};
const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);

export class TextileAppGrid extends Component {
    static template = "textile_base.AppGrid";

    searchInputRef = signal.ref();
    scrollRef = signal.ref();
    stageRef = signal.ref();

    setup() {
        this.menuService = useService("menu");
        this.titleService = useService("title");
        this.largeScreen = window.matchMedia(LARGE_SCREEN_QUERY);
        this.reducedMotion = window.matchMedia(REDUCED_MOTION_QUERY);

        // Rolling scroll state. It lives outside the reactive state on purpose:
        // it changes every frame and is applied straight to the DOM.
        this.metrics = null;
        this.rowEls = [];
        this.rowStyleCache = [];
        this.offset = 0;
        this.target = 0;
        this.frame = 0;
        this.lastTick = 0;
        this.settleTimer = 0;
        this.touch = null;
        // Opening animation: pending until the grid is rendered, then
        // { start, from } while it plays.
        this.introPending = false;
        this.intro = null;
        // Search animation: tile positions captured before a re-render.
        this.renderedQuery = "";
        this.tileRectsBefore = null;

        this.state = proxy({
            isOpen: false,
            query: "",
        });

        useListener(this.env.bus, "TEXTILE_THEME:OPEN_APP_GRID", () => {
            this.state.isOpen = true;
            this.state.query = "";
            this.resetScroll();
            this.introPending = true;
        });
        useListener(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.isOpen = false;
        });
        useListener(window, "keydown", (ev) => this.onWindowKeydown(ev));
        useListener(window, "resize", () => {
            this.measure();
            this.renderRows();
        });
        useListener(this.reducedMotion, "change", () => {
            this.intro = null;
            this.measure();
            this.renderRows();
        });

        useEffect(
            () => {
                document.body.classList.toggle("o_textile_home_menu_open", this.state.isOpen);
                if (this.state.isOpen) {
                    const parts = this.titleService.getParts();
                    const cleared = Object.fromEntries(Object.keys(parts).map((k) => [k, null]));
                    this.titleService.setParts({ ...cleared, zopenerp: "Odoo" });
                    this.searchInputRef()?.focus();
                } else {
                    this.titleService.setParts({ zopenerp: null });
                }
            },
            () => [this.state.isOpen]
        );

        // Rows are (re)measured after every render, before the browser paints.
        onMounted(() => {
            this.measure();
            this.renderRows();
        });
        onWillPatch(() => this.captureTilesBeforeSearch());
        onPatched(() => {
            this.measure();
            this.startIntroIfPending();
            this.renderRows();
            this.animateSearchChange();
        });

        onWillDestroy(() => {
            cancelAnimationFrame(this.frame);
            clearTimeout(this.settleTimer);
            document.body.classList.remove("o_textile_home_menu_open");
        });
    }

    get apps() {
        const allApps = this.menuService.getApps();
        const q = this.state.query.trim().toLowerCase();
        if (!q) {
            return allApps;
        }
        return allApps.filter((app) => (app.name || "").toLowerCase().includes(q));
    }

    /**
     * Rows of apps to render. When the list loops and has few rows, the rows
     * are rendered more than once so a row can be in two places at a time
     * (e.g. leaving at the top while coming in again at the bottom).
     */
    get rows() {
        const apps = this.apps;
        const rows = [];
        for (let i = 0; i < apps.length; i += APPS_PER_ROW) {
            rows.push(apps.slice(i, i + APPS_PER_ROW));
        }
        const loops = rows.length > VISIBLE_ROWS;
        const copies = loops ? Math.ceil(LOOP_MIN_RENDERED_ROWS / rows.length) : 1;
        const rendered = [];
        for (let copy = 0; copy < copies; copy++) {
            rows.forEach((rowApps, index) => {
                rendered.push({ key: `${copy}_${index}`, index, apps: rowApps });
            });
        }
        return rendered;
    }

    /**
     * "5 apps" / "1 app" / "No apps", shown in the search bar while searching.
     */
    get resultCountLabel() {
        const count = this.apps.length;
        if (!count) {
            return _t("No apps");
        }
        return count === 1 ? _t("1 app") : _t("%s apps", count);
    }

    /**
     * Splits an app name around the first case-insensitive match of the
     * search text, so the matched letters can be highlighted.
     */
    getNameParts(app) {
        const name = app.name || "";
        const q = this.state.query.trim();
        const index = q ? name.toLowerCase().indexOf(q.toLowerCase()) : -1;
        if (index < 0) {
            return { before: name, match: "", after: "" };
        }
        return {
            before: name.slice(0, index),
            match: name.slice(index, index + q.length),
            after: name.slice(index + q.length),
        };
    }

    isActive(app) {
        return this.menuService.getCurrentApp()?.id === app.id;
    }

    getAppInitials(app) {
        return ((app.name || "?").trim().slice(0, 2) || "?").toUpperCase();
    }

    getAppHref(app) {
        if (!app.actionID) {
            return `#menu_id=${app.id}`;
        }
        return `/odoo/${app.actionPath || "action-" + app.actionID}`;
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value;
        this.resetScroll();
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter" && this.apps.length) {
            ev.preventDefault();
            this.onAppClick(this.apps[0]);
        }
    }

    clearQuery() {
        this.state.query = "";
        this.resetScroll();
        this.searchInputRef()?.focus();
    }

    async onAppClick(app) {
        this.state.isOpen = false;
        this.titleService.setParts({ zopenerp: null });
        await this.menuService.selectMenu(app);
    }

    // ------------------------------------------------------------------
    // Rolling scroll: input
    // ------------------------------------------------------------------

    resetScroll() {
        clearTimeout(this.settleTimer);
        this.intro = null;
        this.offset = 0;
        this.target = 0;
        this.scrollRef()?.scrollTo({ top: 0 });
    }

    /**
     * Limits a scroll offset to the list; a looping list has no limits.
     */
    clampOffset(offset) {
        const m = this.metrics;
        if (!m) {
            return 0;
        }
        return m.looping ? offset : clamp(offset, 0, m.maxOffset);
    }

    nearestRowOffset(offset) {
        const pitch = this.metrics.pitch;
        return this.clampOffset(Math.round(offset / pitch) * pitch);
    }

    scrollToOffset(target) {
        this.intro = null;
        this.target = this.clampOffset(target);
        this.startAnimation();
    }

    scrollByRows(count) {
        if (!this.metrics) {
            return;
        }
        const base = this.nearestRowOffset(this.target);
        this.scrollToOffset(base + count * this.metrics.pitch);
    }

    onWheel(ev) {
        if (!this.metrics) {
            return; // small screens: native scrolling
        }
        ev.preventDefault();
        if (!ev.deltaY) {
            return;
        }
        if (this.isWheelNotch(ev)) {
            // Mouse wheel: exactly one row per notch, queued when spun fast.
            clearTimeout(this.settleTimer);
            this.scrollByRows(Math.sign(ev.deltaY));
            return;
        }
        // Touchpad: free glide, settling on the nearest row once idle.
        let delta = ev.deltaY;
        if (ev.deltaMode === 1) {
            delta *= WHEEL_LINE_PX;
        } else if (ev.deltaMode === 2) {
            delta *= this.metrics.pitch * VISIBLE_ROWS;
        }
        this.scrollToOffset(this.target + delta);
        clearTimeout(this.settleTimer);
        this.settleTimer = setTimeout(() => {
            if (this.metrics) {
                this.scrollToOffset(this.nearestRowOffset(this.target));
            }
        }, WHEEL_SETTLE_DELAY);
    }

    /**
     * Best guess whether a wheel event comes from a notched mouse wheel rather
     * than a touchpad: line/page based deltas (Firefox), or the legacy
     * wheelDelta being a whole multiple of 120 (Chromium, Safari).
     */
    isWheelNotch(ev) {
        if (ev.deltaMode !== 0) {
            return true;
        }
        const legacy = ev.wheelDeltaY;
        return typeof legacy === "number" && legacy !== 0 && legacy % 120 === 0;
    }

    onTouchStart(ev) {
        if (!this.metrics || ev.touches.length !== 1) {
            return;
        }
        clearTimeout(this.settleTimer);
        this.intro = null;
        const y = ev.touches[0].clientY;
        this.target = this.offset;
        this.touch = { startY: y, startOffset: this.offset, lastY: y, lastTime: ev.timeStamp, velocity: 0 };
    }

    onTouchMove(ev) {
        if (!this.touch || ev.touches.length !== 1) {
            return;
        }
        ev.preventDefault();
        const y = ev.touches[0].clientY;
        const dt = Math.max(1, ev.timeStamp - this.touch.lastTime);
        const instant = (this.touch.lastY - y) / dt;
        this.touch.velocity = 0.8 * instant + 0.2 * this.touch.velocity;
        this.touch.lastY = y;
        this.touch.lastTime = ev.timeStamp;
        this.offset = this.target = this.clampOffset(this.touch.startOffset + (this.touch.startY - y));
        this.renderRows();
    }

    onTouchEnd() {
        if (!this.touch) {
            return;
        }
        const projected = this.offset + this.touch.velocity * TOUCH_MOMENTUM_MS;
        this.touch = null;
        if (this.metrics) {
            this.scrollToOffset(this.nearestRowOffset(projected));
        }
    }

    onWindowKeydown(ev) {
        if (!this.state.isOpen) {
            return;
        }
        const keys = { PageDown: VISIBLE_ROWS, PageUp: -VISIBLE_ROWS, ArrowDown: 1, ArrowUp: -1 };
        if (!(ev.key in keys)) {
            return;
        }
        if (this.metrics) {
            ev.preventDefault();
            this.scrollByRows(keys[ev.key]);
            return;
        }
        const scrollEl = this.scrollRef();
        if (scrollEl && (ev.key === "PageDown" || ev.key === "PageUp")) {
            ev.preventDefault();
            const step = Math.max(120, scrollEl.clientHeight * 0.75);
            scrollEl.scrollBy({ top: ev.key === "PageDown" ? step : -step, behavior: "smooth" });
        }
    }

    onScroll() {
        // On large screens the viewport never scrolls natively; undo any scroll
        // the browser does on its own (e.g. to reveal a focused tile).
        const scrollEl = this.scrollRef();
        if (this.metrics && scrollEl && scrollEl.scrollTop !== 0) {
            scrollEl.scrollTop = 0;
        }
    }

    onFocusIn(ev) {
        if (!this.metrics) {
            return;
        }
        this.onScroll();
        const rowEl = ev.target.closest(".o_textile_app_row");
        const index = this.rowEls.indexOf(rowEl);
        if (index < 0) {
            return;
        }
        // Slot the focused row will have once the current glide ends.
        const slot = this.rowSlot(index, this.nearestRowOffset(this.target));
        if (slot < 0) {
            this.scrollByRows(Math.floor(slot));
        } else if (slot > VISIBLE_ROWS - 1) {
            this.scrollByRows(Math.ceil(slot - (VISIBLE_ROWS - 1)));
        }
    }

    // ------------------------------------------------------------------
    // Rolling scroll: animation
    // ------------------------------------------------------------------

    startAnimation() {
        if (this.frame) {
            return;
        }
        this.lastTick = performance.now();
        this.frame = requestAnimationFrame((now) => this.tick(now));
    }

    tick(now) {
        this.frame = 0;
        const dt = clamp(now - this.lastTick, 0, 64);
        this.lastTick = now;
        if (this.intro) {
            const progress = clamp((now - this.intro.start) / INTRO_MS, 0, 1);
            this.offset = this.intro.from * (1 - easeOutCubic(progress));
            if (progress >= 1) {
                this.intro = null;
                this.offset = this.target;
            }
        } else if (!this.touch) {
            const diff = this.target - this.offset;
            if (Math.abs(diff) < 0.2) {
                this.offset = this.target;
            } else {
                this.offset += diff * (1 - Math.exp(-dt / SCROLL_EASE_MS));
            }
        }
        this.renderRows();
        if (this.intro || (!this.touch && this.offset !== this.target)) {
            this.frame = requestAnimationFrame((t) => this.tick(t));
        }
    }

    /**
     * Reads the layout once per render/resize; every animation frame then only
     * writes transforms and opacities.
     */
    measure() {
        const scrollEl = this.scrollRef();
        const rowEls = scrollEl ? [...scrollEl.querySelectorAll(".o_textile_app_row")] : [];

        // Strips are rebuilt lazily from the current tiles after every render.
        for (const rowEl of rowEls) {
            rowEl.classList.remove("is-bending");
            rowEl.querySelector(":scope > .o_textile_app_row_bend")?.replaceChildren();
        }
        this.rowStyleCache = rowEls.map(() => ({}));
        this.rowEls = rowEls;

        if (!scrollEl || !rowEls.length || !this.largeScreen.matches) {
            for (const rowEl of rowEls) {
                Object.assign(rowEl.style, { transform: "", opacity: "", visibility: "", pointerEvents: "" });
            }
            if (scrollEl) {
                scrollEl.style.maxHeight = "";
                scrollEl.classList.remove("is-rolling-viewport");
            }
            this.metrics = null;
            return;
        }

        const firstRow = rowEls[0];
        const rowGap = parseFloat(getComputedStyle(firstRow.parentElement).rowGap) || 0;
        const colGap = parseFloat(getComputedStyle(firstRow).columnGap) || 0;
        const paddingBottom = parseFloat(getComputedStyle(scrollEl).paddingBottom) || 0;
        // Rows can differ in height (e.g. app names wrapping on two lines):
        // slots are spaced by the tallest row, and every row is moved from its
        // own place in the flow.
        const rowTops = rowEls.map((el) => el.offsetTop);
        const rowHeights = rowEls.map((el) => el.offsetHeight);
        const rowHeight = Math.max(...rowHeights);
        const pitch = rowHeight + rowGap;
        const restTop = rowTops[0];
        const metrics = {
            pitch,
            rowHeight,
            rowTops,
            rowHeights,
            colPitch: (firstRow.offsetWidth + colGap) / APPS_PER_ROW,
            // Top roller: the top edge of the first slot. Bottom roller: the
            // bottom edge of the last slot. Rows are flat between the two.
            topLine: restTop,
            bottomLine: restTop + (VISIBLE_ROWS - 1) * pitch + rowHeight,
            radius: rowHeight * ROLLER_RADIUS_RATIO,
            maxOffset: Math.max(0, (rowEls.length - VISIBLE_ROWS) * pitch),
            looping: rowEls.length > VISIBLE_ROWS,
        };

        scrollEl.classList.add("is-rolling-viewport");
        scrollEl.style.maxHeight = `${Math.ceil(restTop + VISIBLE_ROWS * pitch - rowGap + paddingBottom)}px`;
        scrollEl.scrollTop = 0;

        this.metrics = metrics;
        this.target = this.clampOffset(this.target);
        if (!this.intro) {
            this.offset = this.clampOffset(this.offset);
        }
    }

    /**
     * Slot of rendered row `index` at scroll `offset`: 0 is the top slot,
     * VISIBLE_ROWS - 1 the bottom one, below 0 past the top roller and above
     * the bottom slot still under the bottom roller. In a looping list the
     * slot wraps around, centred on the visible window, so every row comes
     * back after the last one. While the list is opening it is not wrapped,
     * so the rows feed in from empty.
     */
    rowSlot(index, offset) {
        const m = this.metrics;
        const slot = index - offset / m.pitch;
        if (!m.looping || this.intro) {
            return slot;
        }
        const count = this.rowEls.length;
        const low = -(count - VISIBLE_ROWS) / 2;
        return ((((slot - low) % count) + count) % count) + low;
    }

    get animationsEnabled() {
        return Boolean(this.metrics) && !this.reducedMotion.matches;
    }

    // ------------------------------------------------------------------
    // Opening and search animations
    // ------------------------------------------------------------------

    /**
     * Right after the grid opens, starts the rows one slot-window below the
     * view, wrapped under the bottom roller, and glides them up into place:
     * the rows unroll into view one after another.
     */
    startIntroIfPending() {
        if (!this.introPending || !this.metrics) {
            return;
        }
        this.introPending = false;
        if (!this.animationsEnabled) {
            return;
        }
        this.offset = -VISIBLE_ROWS * this.metrics.pitch;
        this.target = 0;
        this.intro = { start: performance.now(), from: this.offset };
        this.startAnimation();
    }

    /**
     * Before a re-render caused by the search text changing, remembers where
     * each visible tile is on screen.
     */
    captureTilesBeforeSearch() {
        this.tileRectsBefore = null;
        if (this.state.query === this.renderedQuery) {
            return;
        }
        if (!this.animationsEnabled || !this.state.isOpen) {
            return;
        }
        const rects = this.collectTileRects();
        // Nothing on screen yet (e.g. the grid is just opening): no search animation.
        this.tileRectsBefore = rects.size ? rects : null;
    }

    /**
     * After that re-render, slides tiles that stayed visible from their old
     * place to the new one and fades in the tiles that just appeared.
     */
    animateSearchChange() {
        const before = this.tileRectsBefore;
        this.tileRectsBefore = null;
        this.renderedQuery = this.state.query;
        if (!before || !this.animationsEnabled) {
            return;
        }
        for (const [id, { el, rect }] of this.collectTileRects()) {
            const old = before.get(id);
            if (old) {
                const dx = old.rect.left - rect.left;
                const dy = old.rect.top - rect.top;
                if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
                    el.animate(
                        [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }],
                        { duration: SEARCH_MOVE_MS, easing: SEARCH_EASING }
                    );
                }
            } else {
                el.animate([{ opacity: 0 }, { opacity: 1 }], {
                    duration: SEARCH_FADE_MS,
                    easing: "ease-out",
                });
            }
        }
    }

    /**
     * Screen rectangles of the tiles in flat, visible rows, by app id.
     */
    collectTileRects() {
        const rects = new Map();
        for (const rowEl of this.rowEls) {
            if (!rowEl.isConnected || rowEl.style.visibility === "hidden" || rowEl.classList.contains("is-bending")) {
                continue;
            }
            for (const el of rowEl.querySelectorAll(":scope > .o_textile_app_tile")) {
                rects.set(el.dataset.section, { el, rect: el.getBoundingClientRect() });
            }
        }
        return rects;
    }

    /**
     * Places every row from the current scroll offset, like fabric running
     * through a loom:
     * - visible rows form a "/" slant that follows the background stripes, so
     *   rows slide up and to the right while scrolling;
     * - a row reaching the top roller is cut into strips that wrap backwards
     *   around it one after the other: the icons' top edge curls away first,
     *   then the bend travels down through them until they are gone;
     * - rows waiting below come up around the bottom roller the same way in
     *   reverse: their top appears first and they unroll into the last slot.
     */
    renderRows() {
        const m = this.metrics;
        if (!m) {
            return;
        }
        const offset = this.offset;
        const lastSlot = VISIBLE_ROWS - 1;
        const fadeArc = FADE_END * m.radius;
        const reduced = this.reducedMotion.matches;

        this.rowEls.forEach((rowEl, i) => {
            const cache = this.rowStyleCache[i] || (this.rowStyleCache[i] = {});
            const slot = this.rowSlot(i, offset);
            const shiftX = clamp(MAX_SHIFT_COLS * (1 - slot / lastSlot), 0, MAX_SHIFT_COLS) * m.colPitch;
            const height = m.rowHeights[i];
            const rowTop = m.topLine + slot * m.pitch;
            const rowBottom = rowTop + height;
            const half = height / STRIP_COUNT / 2;

            let bending = rowTop < m.topLine - 0.5 || rowBottom > m.bottomLine + 0.5;
            let visible = true;
            let blocked = false;
            let opacity = 1;
            if (bending && reduced) {
                // Reduced motion: no 3D bend, rows just fade past the rollers.
                const past =
                    rowTop < m.topLine
                        ? (m.topLine - rowTop) / height
                        : (rowBottom - m.bottomLine) / height;
                opacity = 1 - smoothstep(0, 0.9, past);
                visible = opacity > 0.01;
                blocked = opacity < 0.6;
                bending = false;
            } else if (bending) {
                // Arc of the strip closest to the flat area: if even that one
                // has faded out, the whole row is out of sight.
                const nearestArc =
                    rowTop < m.topLine ? m.topLine - (rowBottom - half) : rowTop + half - m.bottomLine;
                if (nearestArc >= fadeArc) {
                    visible = false;
                    bending = false;
                } else {
                    blocked = this.bendRow(rowEl, cache, rowTop, height) > BLOCK_CLICKS_BENT_SHARE;
                }
            }
            if (cache.bending !== bending) {
                cache.bending = bending;
                rowEl.classList.toggle("is-bending", bending);
            }
            this.applyStyle(cache, rowEl, {
                // From the row's place in the flow to its slot.
                transform: `translate3d(${shiftX.toFixed(2)}px, ${(rowTop - m.rowTops[i]).toFixed(2)}px, 0)`,
                opacity: opacity >= 0.999 ? "" : opacity.toFixed(3),
                visibility: visible ? "" : "hidden",
                pointerEvents: visible && !blocked ? "" : "none",
            });
        });
    }

    /**
     * Builds the strips of a row: each strip is a thin horizontal band showing
     * a copy of the row's tiles, offset so that the bands line up into the
     * full row when flat. The copies are inert; the real tiles stay in place
     * (invisible) and keep handling clicks.
     */
    buildStrips(rowEl, cache, height) {
        const stripHeight = height / STRIP_COUNT;
        const layer = rowEl.querySelector(":scope > .o_textile_app_row_bend");
        const tiles = [...rowEl.querySelectorAll(":scope > .o_textile_app_tile")];
        layer.inert = true;
        layer.style.perspective = `${ROLLER_PERSPECTIVE}px`;
        const fragment = document.createDocumentFragment();
        const strips = [];
        for (let k = 0; k < STRIP_COUNT; k++) {
            const strip = document.createElement("div");
            strip.className = "o_textile_app_row_strip";
            // Strip edges on whole pixels, overlapping the next strip by 1px to
            // hide seams (invisible since the copies' icon boxes are opaque).
            const top = Math.round(k * stripHeight);
            const bottom = k === STRIP_COUNT - 1 ? Math.ceil(height) : Math.round((k + 1) * stripHeight) + 1;
            strip.style.top = `${top}px`;
            strip.style.height = `${bottom - top}px`;
            const inner = document.createElement("div");
            inner.className = "o_textile_app_row_strip_inner";
            inner.style.height = `${height}px`;
            inner.style.transform = `translateY(${-top}px)`;
            for (const tile of tiles) {
                const copy = tile.cloneNode(true);
                copy.removeAttribute("href");
                copy.removeAttribute("role");
                inner.appendChild(copy);
            }
            strip.appendChild(inner);
            fragment.appendChild(strip);
            strips.push(strip);
        }
        layer.replaceChildren(fragment);
        cache.strips = strips;
        cache.stripStyles = strips.map(() => ({}));
    }

    /**
     * Puts each strip of a row on the roller surface it has reached. Strips
     * still between the rollers stay flat; past a roller line a strip is
     * moved onto the cylinder and tilted to its tangent, so the row bends
     * progressively. Returns the share of the row that is noticeably bent.
     */
    bendRow(rowEl, cache, rowTop, height) {
        const m = this.metrics;
        const stripHeight = height / STRIP_COUNT;
        if (!cache.strips) {
            this.buildStrips(rowEl, cache, height);
        }
        let bent = 0;
        cache.strips.forEach((strip, k) => {
            const center = rowTop + (k + 0.5) * stripHeight;
            let arc = 0;
            let direction = 0;
            if (center < m.topLine) {
                arc = m.topLine - center;
                direction = 1;
            } else if (center > m.bottomLine) {
                arc = center - m.bottomLine;
                direction = -1;
            }
            const style = { transform: "", opacity: "", visibility: "", shade: "" };
            if (direction) {
                const wrap = Math.min(arc / m.radius, MAX_WRAP);
                const lift = m.radius * Math.sin(wrap);
                const shiftY = direction * (arc - lift);
                const depth = -m.radius * (1 - Math.cos(wrap));
                const angle = (direction * wrap * 180) / Math.PI;
                const opacity = 1 - smoothstep(FADE_START, FADE_END, wrap);
                style.transform =
                    `translate3d(0, ${shiftY.toFixed(2)}px, ${depth.toFixed(2)}px) ` +
                    `rotateX(${angle.toFixed(2)}deg)`;
                style.opacity = opacity >= 0.999 ? "" : opacity.toFixed(3);
                style.visibility = opacity <= 0.01 ? "hidden" : "";
                style.shade = (SHADE_MAX * Math.sin(Math.min(wrap, Math.PI / 2))).toFixed(3);
                if (wrap > 0.35) {
                    bent++;
                }
            }
            this.applyStyle(cache.stripStyles[k], strip, style);
        });
        return bent / cache.strips.length;
    }

    applyStyle(cache, el, props) {
        for (const [key, value] of Object.entries(props)) {
            if (cache[key] === value) {
                continue;
            }
            cache[key] = value;
            if (key === "shade") {
                if (value) {
                    el.style.setProperty("--o-textile-row-shade", value);
                } else {
                    el.style.removeProperty("--o-textile-row-shade");
                }
            } else {
                el.style[key] = value;
            }
        }
    }
}

patch(NavBar.prototype, {
    openTextileAppGrid() {
        this.env.bus.trigger("TEXTILE_THEME:OPEN_APP_GRID");
    },
});

// With no action in the URL and no user home action (e.g. right after login),
// show the app grid instead of opening the first app.
patch(WebClient.prototype, {
    _loadDefaultApp() {
        this.env.bus.trigger("TEXTILE_THEME:OPEN_APP_GRID");
    },
});
