/**
 * TidyNest booking.
 *
 * The five-step booking wizard (service, home, date and time, address,
 * review) rendered from the catalogue records of the website, and the cancel
 * confirmation of My Bookings. Prices shown while booking are a preview: the
 * server computes the price again when the booking is submitted.
 */
import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { setElementContent } from "@web/core/utils/html";
import { Interaction } from "@web/public/interaction";

const PHONE_RE = /^[+()\-\s\d]{7,}$/;
const STEPS = ["Service", "Your home", "Date & time", "Address", "Review & confirm"];
const PAYMENTS = [
    { id: "card", icon: "credit-card-light", title: "Pay by card", text: "Charged after your clean" },
    { id: "cash", icon: "money-light", title: "Pay with cash", text: "Handed over after the clean" },
    { id: "transfer", icon: "receipt-light", title: "Bank transfer", text: "Sent after the clean" },
];

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));
/** Prefix every class name of a markup string with tn-. */
const tn = (html) => html.replace(/class="([^"]*)"/g, (m, names) =>
    `class="${names.split(/\s+/).filter(Boolean).map((n) => (n.startsWith("tn-") ? n : `tn-${n}`)).join(" ")}"`);
/** Markup of an icon from its full name, as stored on an extra (ph-oven-light). */
const glyph = (name) => `<i class="tn-i tn-${name}" role="img" aria-hidden="true"></i>`;
/** Markup of a Phosphor icon from its short name: "clock-light". */
const icon = (name) => glyph(`ph-${name}`);
const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parseIso = (iso) => {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d);
};
const prettyDate = (iso, opts = { weekday: "long", month: "long", day: "numeric" }) =>
    parseIso(iso).toLocaleDateString("en-US", opts);
const slotLabel = (t) => {
    const [h] = t.split(":").map(Number);
    return `${h % 12 || 12}:00 ${h < 12 ? "AM" : "PM"}`;
};

export class TidyNestBooking extends Interaction {
    static selector = "[data-tn-booking]";

    setup() {
        const config = JSON.parse(this.el.dataset.config);
        this.cat = config.catalogue;
        this.customer = config.customer;
        this.selected = config.selected;
        this.state = this.freshState();
        this.slots = {};
    }

    start() {
        this.registerCleanup(() => this.el.replaceChildren());
        this.addListener(this.el, "click", this.onClick);
        this.addListener(this.el, "input", this.onInput);
        this.addListener(this.el, "change", this.onInput);
        this.renderWizard();
    }

    // ---------------------------------------------------------------------
    // State and price
    // ---------------------------------------------------------------------

    freshState() {
        const svc = this.cat.services.find((s) => s.id === this.selected);
        return {
            step: svc ? 1 : 0, serviceId: svc ? svc.id : null, bedrooms: 2, bathrooms: 1, addons: [],
            freq: "once", date: null, time: null,
            contact: { name: this.customer.name || "", phone: this.customer.phone || "" },
            address: { street: "", apt: "", city: "", postcode: "", access: this.cat.access[0], notes: "" },
            payment: "card", terms: false, errors: {}, busy: false,
        };
    }

    get service() {
        return this.cat.services.find((s) => s.id === this.state.serviceId);
    }

    money(n) {
        const { symbol, position, decimals } = this.cat.currency;
        const value = Math.round(n * 100) / 100;
        const text = Number.isInteger(value) ? String(value) : value.toFixed(decimals);
        return position === "before" ? `${symbol}${text}` : `${text} ${symbol}`;
    }

    price() {
        const s = this.state;
        const svc = this.service;
        if (!svc) {
            return { lines: [], total: 0 };
        }
        const lines = [[svc.name, svc.base]];
        let sub = svc.base;
        const extraBeds = svc.beds ? Math.max(0, s.bedrooms - 1) : 0;
        if (extraBeds) {
            sub += extraBeds * svc.bed;
            lines.push([`${extraBeds} extra bedroom${extraBeds > 1 ? "s" : ""}`, extraBeds * svc.bed]);
        }
        const extraBaths = Math.max(0, s.bathrooms - 1);
        if (extraBaths) {
            sub += extraBaths * svc.bath;
            lines.push([`${extraBaths} extra bathroom${extraBaths > 1 ? "s" : ""}`, extraBaths * svc.bath]);
        }
        for (const id of s.addons) {
            const addon = this.cat.addons.find((a) => a.id === id);
            sub += addon.price;
            lines.push([addon.name, addon.price]);
        }
        return { lines, total: sub };
    }

    // ---------------------------------------------------------------------
    // Rendering
    // ---------------------------------------------------------------------

    show(html, target = this.el) {
        setElementContent(target, markup(tn(html)));
    }

    renderWizard() {
        this.show(`
          <div class="bk-wiz">
            <header class="bk-head">
              <div class="bk-head-top">
                <span class="label"><span class="label-num">(✦)</span> Book a Cleaning</span>
                <span class="bk-hello">Signed in as <b>${esc(this.customer.name.split(" ")[0])}</b></span>
              </div>
              <ol class="bk-steps" data-bk-steps></ol>
            </header>
            <div class="bk-body">
              <div class="bk-main" data-bk-main></div>
              <aside class="bk-summary" data-bk-summary aria-live="polite"></aside>
            </div>
            <footer class="bk-foot">
              <button type="button" class="btn btn-link bk-back" data-back>${icon("arrow-left-light")} Back</button>
              <div class="bk-foot-total"><small>Total</small><b data-bk-total>0</b></div>
              <button type="button" class="btn btn-primary bk-next" data-next></button>
            </footer>
          </div>`);
        this.paint();
    }

    paint(scroll) {
        const s = this.state;
        const q = (sel) => this.el.querySelector(sel);
        this.show(STEPS.map((label, i) => `
          <li class="${i < s.step ? "is-done" : ""} ${i === s.step ? "is-current" : ""}">
            <button type="button" ${i < s.step ? `data-goto="${i}"` : "disabled"}><span>${i < s.step ? icon("check-bold") : i + 1}</span>${label}</button>
          </li>`).join(""), q("[data-bk-steps]"));
        this.show(this[`step${s.step}`](), q("[data-bk-main]"));
        this.paintSummary();
        q("[data-back]").style.visibility = s.step === 0 ? "hidden" : "visible";
        const next = q("[data-next]");
        next.disabled = s.busy;
        const total = this.money(this.price().total);
        next.innerHTML = tn(s.step === 4
            ? `Request Booking · ${total}`
            : s.step === 3 ? `Review &amp; Confirm ${icon("arrow-right-light")}` : `Continue ${icon("arrow-right-light")}`);
        if (scroll) {
            this.scrollToApp();
        }
    }

    paintSummary() {
        const s = this.state;
        const svc = this.service;
        const p = this.price();
        const row = (k, v) => `<div class="bk-sum-row"><span>${k}</span><b>${v}</b></div>`;
        const freq = this.cat.frequencies.find((f) => f.id === s.freq);
        this.show(`
          <h3>Your booking</h3>
          ${svc ? `<div class="bk-sum-svc">${svc.img ? `<img src="${svc.img}" alt="">` : ""}<div><b>${esc(svc.name)}</b><small>${esc(svc.time)} · ${svc.beds ? s.bedrooms + " bed · " : ""}${s.bathrooms} bath</small></div></div>`
            : `<p class="bk-sum-empty">${icon("sparkle-light")} Choose a service to see your price.</p>`}
          ${s.date ? row(`${icon("calendar-blank-light")} Date`, prettyDate(s.date, { weekday: "short", month: "short", day: "numeric" }) + (s.time ? " · " + slotLabel(s.time) : "")) : ""}
          ${svc && svc.freq ? row(`${icon("arrows-clockwise-light")} Frequency`, freq.label) : ""}
          ${s.address.street && s.step > 3 ? row(`${icon("map-pin-light")} Address`, esc(s.address.street)) : ""}
          ${p.lines.length ? `<div class="bk-sum-lines">${p.lines.map(([k, v]) => `<div class="${v < 0 ? "is-off" : ""}"><span>${esc(k)}</span><span>${v < 0 ? "−" + this.money(-v) : this.money(v)}</span></div>`).join("")}</div>` : ""}
          <div class="bk-sum-total"><span>Total</span><b>${this.money(p.total)}</b></div>`,
        this.el.querySelector("[data-bk-summary]"));
        this.el.querySelector("[data-bk-total]").textContent = this.money(p.total);
    }

    step0() {
        const s = this.state;
        return `
          <h2 class="bk-step-title">Which service do you need?</h2>
          <p class="bk-sub">Prices shown are for a studio or 1-bedroom home. You can add rooms in the next step.</p>
          <div class="bk-svc-grid">
            ${this.cat.services.map((svc) => `
              <button type="button" class="bk-svc ${s.serviceId === svc.id ? "is-on" : ""}" data-svc="${svc.id}" aria-pressed="${s.serviceId === svc.id}">
                ${svc.img ? `<img src="${svc.img}" alt="">` : ""}
                <span class="bk-svc-body">
                  <b>${esc(svc.name)}</b>
                  <small>${esc(svc.desc)}</small>
                  <span class="bk-svc-meta"><span>from <b>${this.money(svc.base)}</b></span><span>${icon("clock-light")} ${esc(svc.time)}</span></span>
                </span>
                <span class="bk-svc-check">${icon("check-bold")}</span>
              </button>`).join("")}
          </div>
          <p class="bk-step-err" data-bk-err role="alert">${s.errors.step || ""}</p>`;
    }

    step1() {
        const s = this.state;
        const svc = this.service;
        const counter = (key, label, ic, min, max, disabled) => `
          <div class="bk-counter ${disabled ? "is-disabled" : ""}">
            <span class="bk-counter-label">${icon(ic)} ${label}</span>
            <div class="bk-counter-ctrl">
              <button type="button" data-count="${key}" data-delta="-1" aria-label="Fewer ${label.toLowerCase()}" ${disabled || s[key] <= min ? "disabled" : ""}>${icon("minus-bold")}</button>
              <b>${disabled ? "–" : s[key]}</b>
              <button type="button" data-count="${key}" data-delta="1" aria-label="More ${label.toLowerCase()}" ${disabled || s[key] >= max ? "disabled" : ""}>${icon("plus-bold")}</button>
            </div>
          </div>`;
        return `
          <h2 class="bk-step-title">Tell us about your home</h2>
          <div class="bk-counters">
            ${counter("bedrooms", "Bedrooms", "bed-light", 1, 6, !svc.beds)}
            ${counter("bathrooms", "Bathrooms", "bathtub-light", 1, 5, false)}
          </div>
          ${svc.beds ? "" : `<p class="bk-note">Bedrooms aren't included in ${esc(svc.name.toLowerCase())}.</p>`}
          <h3 class="bk-h3">How often?</h3>
          ${svc.freq ? `<div class="bk-chips">
              ${this.cat.frequencies.map((f) => `<button type="button" class="bk-chip ${s.freq === f.id ? "is-on" : ""}" data-freq="${f.id}" aria-pressed="${s.freq === f.id}">${f.label}</button>`).join("")}
            </div>`
            : `<p class="bk-note">${esc(svc.name)} is a one-time service.</p>`}
          ${this.cat.addons.length ? `<h3 class="bk-h3">Add extras <span class="opt">(optional)</span></h3>
          <div class="bk-addons">
            ${this.cat.addons.map((a) => `
              <button type="button" class="bk-addon ${s.addons.includes(a.id) ? "is-on" : ""}" data-addon="${a.id}" aria-pressed="${s.addons.includes(a.id)}">
                ${glyph(esc(a.icon))}<span>${esc(a.name)}</span><b>+${this.money(a.price)}</b>
              </button>`).join("")}
          </div>` : ""}`;
    }

    nextDays() {
        const out = [];
        const base = new Date();
        base.setHours(0, 0, 0, 0);
        for (let i = 1; i <= this.cat.days; i++) {
            const d = new Date(base);
            d.setDate(base.getDate() + i);
            out.push(d);
        }
        return out;
    }

    isClosed(d) {
        return (
            (this.cat.closed !== "none" && String((d.getDay() + 6) % 7) === this.cat.closed) ||
            this.cat.blocked.includes(isoDate(d))
        );
    }

    step2() {
        const s = this.state;
        const sel = s.date;
        const slots = sel ? this.slots[sel] : null;
        return `
          <h2 class="bk-step-title">When should we come?</h2>
          <p class="bk-sub">Choose a day in the next ${this.cat.days} days, then an arrival time.</p>
          <div class="bk-days" role="listbox" aria-label="Choose a date">
            ${this.nextDays().map((d) => {
                const iso = isoDate(d);
                const closed = this.isClosed(d);
                return `<button type="button" class="bk-day ${sel === iso ? "is-on" : ""}" data-date="${iso}" ${closed ? "disabled" : ""} aria-pressed="${sel === iso}">
                  <small>${d.toLocaleDateString("en-US", { weekday: "short" })}</small><b>${d.getDate()}</b><small>${closed ? "Closed" : d.toLocaleDateString("en-US", { month: "short" })}</small>
                </button>`;
            }).join("")}
          </div>
          <h3 class="bk-h3">Arrival time ${sel ? `<span class="opt">· ${prettyDate(sel)}</span>` : ""}</h3>
          ${sel && slots ? `<div class="bk-slots">
              ${slots.map(({ time, taken }) => `<button type="button" class="bk-slot ${s.time === time ? "is-on" : ""}" data-time="${time}" ${taken ? "disabled" : ""} aria-pressed="${s.time === time}">${slotLabel(time)}${taken ? "<small>Booked</small>" : ""}</button>`).join("")}
            </div>
            <p class="bk-note">${icon("clock-light")} Your team arrives within a 30-minute window of the chosen time.</p>`
            : sel ? `<p class="bk-note">${icon("clock-light")} Loading times…</p>`
            : `<p class="bk-note">${icon("calendar-blank-light")} Pick a date above to see available times.</p>`}
          <p class="bk-step-err" data-bk-err role="alert">${s.errors.step || ""}</p>`;
    }

    field(id, label, type, ac, ic, ph, value = "", opt = false) {
        return `<div class="bk-field">
          <label for="${id}">${label}${opt ? ' <span class="opt">(optional)</span>' : ""}</label>
          <div class="bk-input">${icon(ic)}<input id="${id}" type="${type}" autocomplete="${ac}" placeholder="${esc(ph)}" value="${esc(value)}"></div>
          <span class="bk-err" data-err="${id}"></span>
        </div>`;
    }

    step3() {
        const a = this.state.address;
        const c = this.state.contact;
        return `
          <h2 class="bk-step-title">Where's your home?</h2>
          <div class="bk-grid2">
            ${this.field("fName", "Full name", "text", "name", "user-light", "Jane Smith", c.name)}
            ${this.field("fPhone", "Phone", "tel", "tel", "phone-light", "(000) 000-0000", c.phone)}
            <div class="bk-span2">${this.field("fStreet", "Street address", "text", "address-line1", "map-pin-light", "123 Example Street", a.street)}</div>
            ${this.field("fApt", "Apartment / unit", "text", "address-line2", "house-light", "Apt 4B", a.apt, true)}
            ${this.field("fCity", "City", "text", "address-level2", "map-pin-light", "Your City", a.city)}
            ${this.field("fPostcode", "ZIP code", "text", "postal-code", "map-pin-light", "00000", a.postcode)}
            <div class="bk-field">
              <label for="fAccess">How will we get in?</label>
              <select id="fAccess">${this.cat.access.map((x) => `<option ${a.access === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
            </div>
            <div class="bk-field bk-span2">
              <label for="fNotes">Notes for your team <span class="opt">(optional)</span></label>
              <textarea id="fNotes" rows="2" placeholder="Pets, parking, priority rooms…">${esc(a.notes)}</textarea>
            </div>
          </div>`;
    }

    step4() {
        const s = this.state;
        const svc = this.service;
        const a = s.address;
        const addons = s.addons.map((id) => this.cat.addons.find((x) => x.id === id).name).join(", ") || "None";
        const block = (title, body, step) => `<div class="bk-review"><div><small>${title}</small><p>${body}</p></div><button type="button" class="bk-edit" data-goto="${step}">Edit</button></div>`;
        const freq = this.cat.frequencies.find((f) => f.id === s.freq);
        return `
          <h2 class="bk-step-title">Review &amp; confirm</h2>
          <div class="bk-reviews">
            ${block("Service", `${esc(svc.name)}<br><span>${svc.beds ? s.bedrooms + " bedroom · " : ""}${s.bathrooms} bathroom${svc.freq ? " · " + freq.label : ""} · Extras: ${esc(addons)}</span>`, 1)}
            ${block("Date &amp; time", `${prettyDate(s.date)}<br><span>Arrival ${slotLabel(s.time)}</span>`, 2)}
            ${block("Address", `${esc(a.street)}${a.apt ? ", " + esc(a.apt) : ""}<br><span>${esc(a.city)} ${esc(a.postcode)} · ${esc(a.access)}</span>`, 3)}
          </div>
          <h3 class="bk-h3">How will you pay?</h3>
          <div class="bk-pay">
            ${PAYMENTS.map((p) => `<button type="button" class="bk-pay-opt ${s.payment === p.id ? "is-on" : ""}" data-pay="${p.id}" aria-pressed="${s.payment === p.id}">${icon(p.icon)}<span><b>${p.title}</b><small>${p.text}</small></span></button>`).join("")}
          </div>
          <p class="bk-note">${icon("lock-simple-light")} Nothing is charged now: you pay after the clean, and we confirm your request by email first.</p>
          <label class="bk-terms ${s.errors.terms ? "has-error" : ""}">
            <input type="checkbox" id="fTerms" ${s.terms ? "checked" : ""}>
            <span>I agree to the booking terms and the 24-hour cancellation policy.</span>
          </label>
          <p class="bk-step-err" data-bk-err role="alert">${s.errors.step || ""}</p>`;
    }

    // ---------------------------------------------------------------------
    // Validation and submit
    // ---------------------------------------------------------------------

    setErr(id, msg) {
        const el = this.el.querySelector(`[data-err="${id}"]`);
        if (el) {
            el.textContent = msg || "";
        }
        const input = this.el.querySelector(`#${id}`);
        if (input) {
            input.closest(".tn-bk-field")?.classList.toggle("tn-has-error", !!msg);
            input.setAttribute("aria-invalid", msg ? "true" : "false");
        }
    }

    stepError(text) {
        const el = this.el.querySelector("[data-bk-err]");
        if (el) {
            el.textContent = text || "";
        }
    }

    validate() {
        const s = this.state;
        s.errors = {};
        if (s.step === 0 && !s.serviceId) {
            s.errors.step = "Please choose a service to continue.";
        }
        if (s.step === 2) {
            if (!s.date) {
                s.errors.step = "Please choose a date.";
            } else if (!s.time) {
                s.errors.step = "Please choose an arrival time.";
            }
        }
        if (s.step === 3) {
            const checks = [
                ["fName", s.contact.name.trim().length >= 2, "Please enter your name."],
                ["fPhone", PHONE_RE.test(s.contact.phone.trim()), "Please enter a valid phone number."],
                ["fStreet", s.address.street.trim().length >= 3, "Please enter your street address."],
                ["fCity", s.address.city.trim().length >= 2, "Please enter your city."],
                ["fPostcode", s.address.postcode.trim().length >= 3, "Please enter your ZIP code."],
            ];
            let first = null;
            for (const [id, ok, msg] of checks) {
                this.setErr(id, ok ? "" : msg);
                if (!ok && !first) {
                    first = id;
                }
            }
            if (first) {
                this.el.querySelector(`#${first}`).focus();
                return false;
            }
        }
        if (s.step === 4 && !s.terms) {
            s.errors.terms = true;
            s.errors.step = "Please accept the booking terms to confirm.";
            this.el.querySelector(".tn-bk-terms")?.classList.add("tn-has-error");
        }
        if (s.errors.step) {
            this.stepError(s.errors.step);
            return false;
        }
        return true;
    }

    async submit() {
        const s = this.state;
        const svc = this.service;
        s.busy = true;
        this.paint();
        const next = this.el.querySelector("[data-next]");
        next.innerHTML = tn(`<span class="bk-spin" aria-hidden="true"></span> Sending your request…`);
        const result = await this.waitFor(rpc("/booking/submit", {
            booking: {
                service: s.serviceId, bedrooms: svc.beds ? s.bedrooms : 0, bathrooms: s.bathrooms,
                addons: s.addons, frequency: svc.freq ? s.freq : "once", date: s.date, time: s.time,
                payment: s.payment, terms: s.terms,
                contact: s.contact, address: s.address,
            },
        }));
        if (result.errors) {
            s.busy = false;
            this.paint();
            this.stepError(result.errors.join(" "));
            return;
        }
        window.location.href = result.url;
    }

    // ---------------------------------------------------------------------
    // Events
    // ---------------------------------------------------------------------

    scrollToApp() {
        const top = this.el.getBoundingClientRect().top + window.scrollY - 110;
        if (window.scrollY > top + 4) {
            const to = window.tidynestScroll?.to;
            if (to) {
                to(Math.max(0, top));
            } else {
                window.scrollTo(0, Math.max(0, top));
            }
        }
    }

    async loadSlots(date) {
        if (this.slots[date]) {
            return;
        }
        this.slots[date] = await this.waitFor(rpc("/booking/slots", { date }));
        if (this.state.date === date && this.state.step === 2) {
            this.paint();
        }
    }

    onClick(ev) {
        const t = ev.target.closest("button");
        if (!t || t.disabled || !this.el.contains(t)) {
            return;
        }
        const d = t.dataset;
        const s = this.state;
        if (d.svc) {
            s.serviceId = d.svc;
            s.errors = {};
            if (!this.service.freq) {
                s.freq = "once";
            }
            this.paint();
        } else if (d.count) {
            const max = d.count === "bedrooms" ? 6 : 5;
            s[d.count] = Math.min(max, Math.max(1, s[d.count] + Number(d.delta)));
            this.paint();
        } else if (d.freq) {
            s.freq = d.freq;
            this.paint();
        } else if (d.addon) {
            const id = Number(d.addon);
            const i = s.addons.indexOf(id);
            if (i > -1) {
                s.addons.splice(i, 1);
            } else {
                s.addons.push(id);
            }
            this.paint();
        } else if (d.date) {
            if (s.date !== d.date) {
                s.time = null;
            }
            s.date = d.date;
            s.errors = {};
            this.paint();
            this.loadSlots(d.date);
        } else if (d.time) {
            s.time = d.time;
            s.errors = {};
            this.paint();
        } else if (d.pay) {
            s.payment = d.pay;
            this.paint();
        } else if (d.goto !== undefined) {
            s.step = Number(d.goto);
            s.errors = {};
            this.paint(true);
        } else if ("back" in d) {
            if (s.step > 0) {
                s.step--;
                s.errors = {};
                this.paint(true);
            }
        } else if ("next" in d && !s.busy) {
            if (!this.validate()) {
                return;
            }
            if (s.step < 4) {
                s.step++;
                s.errors = {};
                this.paint(true);
                if (s.step === 2 && s.date) {
                    this.loadSlots(s.date);
                }
            } else {
                this.submit();
            }
        }
    }

    onInput(ev) {
        const el = ev.target;
        const s = this.state;
        if (el.closest(".tn-bk-field")?.classList.contains("tn-has-error")) {
            this.setErr(el.id, "");
        }
        const map = {
            fName: () => (s.contact.name = el.value),
            fPhone: () => (s.contact.phone = el.value),
            fStreet: () => (s.address.street = el.value),
            fApt: () => (s.address.apt = el.value),
            fCity: () => (s.address.city = el.value),
            fPostcode: () => (s.address.postcode = el.value),
            fAccess: () => (s.address.access = el.value),
            fNotes: () => (s.address.notes = el.value),
            fTerms: () => {
                s.terms = el.checked;
                if (el.checked) {
                    this.el.querySelector(".tn-bk-terms")?.classList.remove("tn-has-error");
                    this.stepError("");
                }
            },
        };
        map[el.id]?.();
    }
}

/**
 * My Bookings: asks for a confirmation before a booking is cancelled.
 */
export class TidyNestBookings extends Interaction {
    static selector = "[data-tn-bookings]";

    start() {
        this.addListener(this.el, "click", (ev) => {
            const cancel = ev.target.closest("[data-tn-cancel]");
            const keep = ev.target.closest("[data-tn-keep]");
            if (!cancel && !keep) {
                return;
            }
            const info = ev.target.closest(".tn-bk-booking-info");
            info.querySelector("[data-tn-actions]").hidden = !!cancel;
            info.querySelector(".tn-bk-confirm-cancel").hidden = !cancel;
        });
        this.registerCleanup(() => {
            for (const el of this.el.querySelectorAll("[data-tn-actions]")) {
                el.hidden = false;
            }
            for (const el of this.el.querySelectorAll(".tn-bk-confirm-cancel")) {
                el.hidden = true;
            }
        });
    }
}

registry
    .category("public.interactions")
    .add("theme_tidynest.booking", TidyNestBooking)
    .add("theme_tidynest.bookings", TidyNestBookings);

/**
 * Add to Calendar menus: close the open menu on an outside click or Escape.
 */
export class TidyNestCalendarMenu extends Interaction {
    static selector = ".tn-cal";

    start() {
        this.addListener(document, "click", (ev) => {
            if (!this.el.contains(ev.target)) {
                this.el.removeAttribute("open");
            }
        });
        this.addListener(document, "keydown", (ev) => {
            if (ev.key === "Escape") {
                this.el.removeAttribute("open");
            }
        });
    }
}

registry.category("public.interactions").add("theme_tidynest.calendar_menu", TidyNestCalendarMenu);
