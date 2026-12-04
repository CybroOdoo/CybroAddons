/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/**
 * Theme Savora — theme.js
 * Comprehensive logic for Sticky header, mobile menu, menu tabs, 
 * cart sidebar, scroll reveal, counters, lightbox, and multi-step reservation system.
 * Migrated to Odoo 20 Public Interaction Architecture (Vanilla JS).
 */

function showRequestError(root, message) {
    let error = root.querySelector(".sv-request-error");
    if (!error) {
        error = document.createElement("p");
        error.className = "sv-request-error alert alert-warning";
        error.setAttribute("role", "alert");
        const panel = [...root.querySelectorAll(".sv-res-step-panel")].find(el => el.getClientRects().length);
        (panel || root).prepend(error);
    }
    error.textContent = message;
}


export class SavoraTheme extends Interaction {
    static selector = "#wrapwrap";

    dynamicContent = {
        _window: {
            "t-on-scroll": this._onWindowScroll,
        },
        _document: {
            "t-on-product_added_to_cart": () => this._onOpenCart(),
        },
        ".sv-tab": {
            "t-on-click": this._onTabClick,
        },
        ".menu-tab": {
            "t-on-click": this._onMenuTabClick,
        },
        ".savora-cart-toggle": {
            "t-on-click": this._onOpenCart,
        },
        ".sv-close-cart": {
            "t-on-click": this._onCloseCart,
        },
        "#restaurant_cart_backdrop": {
            "t-on-click": this._onCloseCart,
        },
        ".rs-section-btn": {
            "t-on-click": this._onSidebarAccordionClick,
        },
        ".js_see_all_reviews": {
            "t-on-click": this._onSeeAllReviews,
        },
        'a[href^="#"]': {
            "t-on-click": this._onSmoothScroll,
        },
        ".js_check_product": {
            "t-on-click": this._onAddToCartClick,
        },
    };

    /**
     * @override
     */
    start() {
        this._initStickyHeader();
        this._initActiveNav();
        this._initScrollReveal();
        this._initCounters();
        this._initGalleryLightbox();
        this._initEditableDemoCheckoutFields();
    }

    /* ─── Header & Navigation ─── */

    _onWindowScroll() {
        const header = document.getElementById("sv-header");
        if (!header) return;
        if (window.scrollY > 50) {
            header.classList.add("scrolled");
        } else {
            header.classList.remove("scrolled");
        }
    }

    _initStickyHeader() {
        this._onWindowScroll();
    }

    _initActiveNav() {
        const path = window.location.pathname;
        const links = this.el.querySelectorAll(".sv-nav-link, .sv-mobile-nav-link");
        links.forEach((link) => {
            if (link.getAttribute("href") === path) {
                link.classList.add("active");
            }
        });
    }

    /* ─── Tabs & Filters ─── */

    _onTabClick(ev) {
        const tab = ev.currentTarget;
        const filter = String(tab.dataset.filter);
        const section = tab.closest(".s_savora_menu") || this.el;
        section.querySelectorAll(".sv-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        section.querySelectorAll(".sv-mcard-col").forEach((card) => {
            if (String(card.dataset.filter) === filter) {
                card.classList.remove("sv-menu-hidden");
                card.style.display = "";
                card.style.animation = "fadeInUp 0.6s ease forwards";
            } else {
                card.style.display = "none";
            }
        });
    }

    _onMenuTabClick(ev) {
        const tab = ev.currentTarget;
        const filter = String(tab.getAttribute("data-f"));
        document.querySelectorAll(".menu-tab").forEach((t) => t.classList.remove("active"));
        document.querySelectorAll(`.menu-tab[data-f="${filter}"]`).forEach((t) => t.classList.add("active"));
        document.querySelectorAll(".menu-category").forEach((cat) => {
            if (String(cat.getAttribute("data-c")) === filter) {
                cat.classList.remove("sv-menu-hidden");
                cat.style.display = "block";
            } else {
                cat.style.display = "none";
            }
        });
    }

    _onSeeAllReviews(ev) {
        ev.preventDefault();
        const hiddenCards = document.querySelectorAll(".r-card.r-hidden");
        hiddenCards.forEach((card) => card.classList.remove("r-hidden"));
        ev.currentTarget.style.display = "none";
    }

    _onSidebarAccordionClick(ev) {
        ev.preventDefault();
        const btn = ev.currentTarget;
        const targetId = btn.getAttribute("data-rs-target");
        const body = document.getElementById(targetId);
        if (!body) return;
        body.classList.toggle("rs-open");
        btn.classList.toggle("rs-open");
    }

    _onSmoothScroll(ev) {
        const href = ev.currentTarget.getAttribute("href");
        if (!href || href === "#" || href.length < 2) return;
        try {
            const target = document.querySelector(href);
            if (target) {
                ev.preventDefault();
                const top = target.getBoundingClientRect().top + window.scrollY - 90;
                window.scrollTo({ top, behavior: "smooth" });
            }
        } catch (_) {
            // Ignore invalid selector in href
        }
    }

    /* ─── Cart Sidebar Drawer ─── */

    _onAddToCartClick() {
        // Fallback: trigger cart drawer if product_added_to_cart event does not fire immediately
        setTimeout(() => {
            this._onOpenCart();
        }, 800);
    }

    _onOpenCart(ev) {
        if (ev) ev.preventDefault();
        const sidebar = document.getElementById("savora_cart_sidebar");
        const backdrop = document.getElementById("restaurant_cart_backdrop");
        if (sidebar) sidebar.classList.add("open");
        if (backdrop) backdrop.classList.add("open");
        document.body.style.overflow = "hidden";
        this._loadCartData();
    }

    _onCloseCart(ev) {
        if (ev) ev.preventDefault();
        const sidebar = document.getElementById("savora_cart_sidebar");
        const backdrop = document.getElementById("restaurant_cart_backdrop");
        if (sidebar) sidebar.classList.remove("open");
        if (backdrop) backdrop.classList.remove("open");
        document.body.style.overflow = "";
    }

    async _loadCartData() {
        const list = document.getElementById("sv_cart_list");
        const loading = document.getElementById("sv_cart_loading");
        if (!list) return;
        if (loading) loading.classList.remove("d-none");
        list.innerHTML = "";

        try {
            const response = await fetch("/shop/cart", {
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            const html = await response.text();
            if (loading) loading.classList.add("d-none");

            const parser = new DOMParser();
            const doc = parser.parseFromString(html, "text/html");
            const cartProducts = doc.querySelectorAll("#cart_products .o_cart_product");
            let totalQty = 0;

            if (cartProducts.length > 0) {
                cartProducts.forEach((el) => {
                    const name = el.querySelector('a[name="o_cart_line_product_link"] h6')?.textContent.trim() || "Product";
                    const attrEl = el.querySelector(".d-inline-flex .text-muted");
                    const descEl = el.querySelector(".text-muted.small span");
                    let desc = "";
                    if (attrEl) {
                        const attrText = attrEl.textContent.trim().replace(/^-/, "").trim();
                        if (attrText && attrText !== "-") desc += attrText;
                    }
                    if (descEl) {
                        const descText = descEl.textContent.trim();
                        if (descText) desc += (desc ? ", " : "") + descText;
                    }
                    const imgEl = el.querySelector(".o_cart_product_image img");
                    const imgUrl = imgEl ? imgEl.getAttribute("src") : "";
                    const priceEl = el.querySelector('[name="website_sale_cart_line_price"]');
                    const priceText = priceEl ? priceEl.textContent.trim().replace(/\s+/g, " ") : "";
                    const qtyEl = el.querySelector("input.js_quantity");
                    const qtyVal = qtyEl ? parseInt(qtyEl.getAttribute("value") || qtyEl.value || "1", 10) : 1;
                    totalQty += qtyVal;

                    const itemDiv = document.createElement("div");
                    itemDiv.className = "sv-cart-item";
                    itemDiv.innerHTML = `
                        <div class="sv-cart-item-img">
                            <img src="${imgUrl}" alt="${name}"/>
                        </div>
                        <div class="sv-cart-item-info">
                            <div class="sv-cart-item-name">${name}${desc ? " (" + desc + ")" : ""}</div>
                            <div class="sv-cart-item-qty">Qty: ${qtyVal}</div>
                            <div class="sv-cart-item-price">${priceText}</div>
                        </div>
                    `;
                    list.appendChild(itemDiv);
                });

                const subtotalEl = doc.querySelector('tr[name="o_order_total_untaxed"] .monetary_field') ||
                                  doc.querySelector('tr[name="o_order_total"] .monetary_field');
                const subtotalVal = subtotalEl ? subtotalEl.textContent.trim().replace(/\s+/g, " ") : "$0.00";
                const totalDisplay = document.querySelector(".sv-sidebar-cart-total");
                if (totalDisplay) totalDisplay.textContent = subtotalVal;
            } else {
                list.innerHTML = '<div class="sv-cart-empty"><i class="oi" data-icon="shopping_bag"></i><p>Your cart is empty.</p></div>';
                const totalDisplay = document.querySelector(".sv-sidebar-cart-total");
                if (totalDisplay) totalDisplay.textContent = "$0.00";
            }

            const countDisplay = document.querySelector(".sv-sidebar-cart-count");
            if (countDisplay) countDisplay.textContent = totalQty;
            const navQty = document.querySelector(".my_cart_quantity");
            if (navQty) {
                if (totalQty === 0) {
                    navQty.classList.add("d-none");
                } else {
                    navQty.textContent = totalQty;
                    navQty.classList.remove("d-none");
                }
            }
        } catch (e) {
            if (loading) loading.classList.add("d-none");
            showRequestError(this.el, "Unable to load data. Please try again.");
        }
    }

    /* ─── UI Utilities & Animations ─── */

    _initScrollReveal() {
        const els = this.el.querySelectorAll(".sv-reveal");
        if (!els.length || !("IntersectionObserver" in window)) return;
        const obs = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("visible");
                    obs.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });
        els.forEach((el) => obs.observe(el));
    }

    _initCounters() {
        const els = this.el.querySelectorAll(".sv-num");
        if (!els.length || !("IntersectionObserver" in window)) return;
        const obs = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    const el = entry.target;
                    const target = parseInt(el.textContent.replace(/[^0-9]/g, ""), 10);
                    if (!isNaN(target)) {
                        const duration = 1200;
                        const startTime = performance.now();
                        const updateCount = (currentTime) => {
                            const elapsed = currentTime - startTime;
                            const progress = Math.min(elapsed / duration, 1);
                            el.textContent = Math.floor(progress * target);
                            if (progress < 1) {
                                requestAnimationFrame(updateCount);
                            } else {
                                el.textContent = target;
                            }
                        };
                        requestAnimationFrame(updateCount);
                    }
                    obs.unobserve(el);
                }
            });
        }, { threshold: 0.5 });
        els.forEach((el) => obs.observe(el));
    }

    _initGalleryLightbox() {
        const lightbox = document.getElementById("sv_gallery_lightbox");
        if (!lightbox) return;
        const items = this.el.querySelectorAll(".sv-gallery-item");
        const img = document.getElementById("sv_lightbox_img");
        const caption = document.getElementById("sv_lightbox_caption");
        const dots = document.getElementById("sv_lightbox_dots");
        if (!items.length || !img || !caption) return;

        let activeIndex = 0;
        const showImage = (index) => {
            if (!items.length) return;
            activeIndex = (index + items.length) % items.length;
            const item = items[activeIndex];
            const src = item.dataset.src || item.querySelector("img")?.getAttribute("src") || "";
            const cap = item.dataset.caption || item.querySelector("img")?.getAttribute("alt") || "";
            img.setAttribute("src", src);
            img.setAttribute("alt", cap);
            caption.textContent = cap;
            if (dots) {
                dots.querySelectorAll(".sv-lb-dot").forEach((d, i) => {
                    d.classList.toggle("active", i === activeIndex);
                });
            }
        };

        if (dots) {
            dots.innerHTML = "";
            items.forEach((_, idx) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "sv-lb-dot";
                btn.setAttribute("aria-label", `Show image ${idx + 1}`);
                btn.addEventListener("click", (ev) => {
                    ev.stopPropagation();
                    showImage(idx);
                });
                dots.appendChild(btn);
            });
        }

        items.forEach((item, idx) => {
            item.addEventListener("click", () => {
                showImage(idx);
                lightbox.classList.add("sv-lb-open");
                document.body.style.overflow = "hidden";
            });
        });

        const closeBtn = document.getElementById("sv_lightbox_close");
        if (closeBtn) {
            closeBtn.addEventListener("click", () => {
                lightbox.classList.remove("sv-lb-open");
                document.body.style.overflow = "";
            });
        }

        const prevBtn = document.getElementById("sv_lightbox_prev");
        if (prevBtn) {
            prevBtn.addEventListener("click", (ev) => {
                ev.stopPropagation();
                showImage(activeIndex - 1);
            });
        }

        const nextBtn = document.getElementById("sv_lightbox_next");
        if (nextBtn) {
            nextBtn.addEventListener("click", (ev) => {
                ev.stopPropagation();
                showImage(activeIndex + 1);
            });
        }

        lightbox.addEventListener("click", (ev) => {
            if (ev.target === lightbox) {
                lightbox.classList.remove("sv-lb-open");
                document.body.style.overflow = "";
            }
        });
    }

    _initEditableDemoCheckoutFields() {
        const unlockFields = () => {
            this.el.querySelectorAll('[id^="o_payment_demo_shipping_info_"] input').forEach((inp) => {
                inp.readOnly = false;
            });
            this.el.querySelectorAll('[id^="o_payment_demo_shipping_info_"] select').forEach((sel) => {
                sel.disabled = false;
            });
        };
        unlockFields();
        this.el.querySelectorAll('[id^="o_payment_demo_modal_"]').forEach((modal) => {
            modal.addEventListener("shown.bs.modal", unlockFields);
        });
    }
}

/**
 * Multi-step reservation widget for Theme Savora.
 * Migrated to Odoo 20 Public Interaction Architecture (Vanilla JS).
 */
export class SavoraReservations extends Interaction {
    static selector = ".sv-reservation-wrapper";

    dynamicContent = {
        ".sv-res-input": {
            "t-on-input": this._onGuestInput,
        },
        "#toStep2": {
            "t-on-click": this._onToStep2,
        },
        "#backToStep1": {
            "t-on-click": this._onBackToStep1,
        },
        "#toStep3": {
            "t-on-click": this._onToStep3,
        },
        "#backToStep2": {
            "t-on-click": this._onBackToStep2,
        },
        "#toStep4": {
            "t-on-click": this._onToStep4,
        },
        ".sv-res-party-selector": {
            "t-on-click": this._onPartyClick,
        },
        ".sv-cal-grid": {
            "t-on-click": this._onGridClick,
        },
        ".sv-res-times": {
            "t-on-click": this._onTimesClick,
        },
        ".sv-cal-nav [data-icon='chevron_left']": {
            "t-on-click": this._onPrevMonth,
        },
        ".sv-cal-nav [data-icon='chevron_right']": {
            "t-on-click": this._onNextMonth,
        },
    };

    /**
     * @override
     */
    start() {
        this.step1 = this.el.querySelector("#reserveStep1");
        this.step2 = this.el.querySelector("#reserveStep2");
        this.step3 = this.el.querySelector("#reserveStep3");
        this.step4 = this.el.querySelector("#reserveStep4");
        this.line1 = this.el.querySelector("#resLine1");
        this.line2 = this.el.querySelector("#resLine2");
        this.line3 = this.el.querySelector("#resLine3");

        this.currentViewDate = new Date();
        this.selectedDate = new Date();

        this._renderCalendar();
    }

    /* ─── Calendar & Slots Rendering ─── */

    _renderCalendar() {
        const monthNames = [
            "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
            "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"
        ];
        const month = this.currentViewDate.getMonth();
        const year = this.currentViewDate.getFullYear();
        const today = new Date();

        const titleEl = this.el.querySelector("#calMonthYear");
        if (titleEl) {
            titleEl.textContent = `${monthNames[month]} ${year}`;
        }

        const grid = this.el.querySelector(".sv-cal-grid");
        if (!grid) return;
        grid.innerHTML = "";

        const firstDay = new Date(year, month, 1).getDay();
        const daysInMonth = new Date(year, month + 1, 0).getDate();
        const prevMonthLastDay = new Date(year, month, 0).getDate();

        // Muted days from previous month
        for (let i = firstDay - 1; i >= 0; i--) {
            const cell = document.createElement("div");
            cell.className = "sv-cal-day muted";
            cell.textContent = String(prevMonthLastDay - i);
            grid.appendChild(cell);
        }

        // Days in current month
        for (let i = 1; i <= daysInMonth; i++) {
            const cell = document.createElement("div");
            let cls = "sv-cal-day";
            if (
                this.selectedDate.getDate() === i &&
                this.selectedDate.getMonth() === month &&
                this.selectedDate.getFullYear() === year
            ) {
                cls += " active";
            }
            if (
                new Date(year, month, i) < new Date(today.getFullYear(), today.getMonth(), today.getDate())
            ) {
                cls += " muted";
            }
            cell.className = cls;
            cell.textContent = String(i);
            grid.appendChild(cell);
        }

        // Muted days from next month to fill 42 cells (6 rows)
        const totalCells = 42;
        const remainingCells = totalCells - (firstDay + daysInMonth);
        for (let i = 1; i <= remainingCells; i++) {
            const cell = document.createElement("div");
            cell.className = "sv-cal-day muted";
            cell.textContent = String(i);
            grid.appendChild(cell);
        }

        this._updateSlots();
    }

    _onPrevMonth() {
        this.currentViewDate.setDate(1);
        this.currentViewDate.setMonth(this.currentViewDate.getMonth() - 1);
        this._renderCalendar();
    }

    _onNextMonth() {
        this.currentViewDate.setDate(1);
        this.currentViewDate.setMonth(this.currentViewDate.getMonth() + 1);
        this._renderCalendar();
    }

    _onPartyClick(ev) {
        const step = ev.target.closest(".sv-res-step");
        if (!step) return;
        this.el.querySelectorAll(".sv-res-step").forEach((s) => s.classList.remove("active"));
        step.classList.add("active");
        this._updateReviewData();
    }

    _onGridClick(ev) {
        const dayEl = ev.target.closest(".sv-cal-day");
        if (!dayEl || dayEl.classList.contains("muted")) return;

        this.selectedDate = new Date(this.currentViewDate);
        this.selectedDate.setDate(parseInt(dayEl.textContent.trim(), 10));

        this.el.querySelectorAll(".sv-cal-day").forEach((d) => d.classList.remove("active"));
        dayEl.classList.add("active");
        this._updateSlots();
    }

    async _updateSlots() {
        const requestId = this.slotRequestId = (this.slotRequestId || 0) + 1;
        this.el.querySelectorAll(".sv-res-time").forEach(el => el.remove());
        const year = this.selectedDate.getFullYear();
        const month = String(this.selectedDate.getMonth() + 1).padStart(2, "0");
        const day = String(this.selectedDate.getDate()).padStart(2, "0");
        const dateVal = `${year}-${month}-${day}`;

        try {
            const data = await this.waitFor(rpc("/reservations/get_slots", { date_str: dateVal }));
            if (requestId !== this.slotRequestId) return;
            const times = this.el.querySelector(".sv-res-times");
            if (!times) return;
            times.innerHTML = "";

            if (data && data.available_times && data.available_times.length) {
                data.available_times.forEach((t, i) => {
                    const slotDiv = document.createElement("div");
                    slotDiv.className = `sv-res-time ${i === 0 ? "active" : ""}`;
                    slotDiv.textContent = t;
                    times.appendChild(slotDiv);
                });
            } else {
                times.innerHTML = '<p class="text-muted p-3">No available slots.</p>';
            }
            this._updateReviewData();
        } catch (e) {
            showRequestError(this.el, "Unable to load data. Please try again.");
        }
    }

    _onTimesClick(ev) {
        const timeEl = ev.target.closest(".sv-res-time");
        if (!timeEl) return;
        this.el.querySelectorAll(".sv-res-time").forEach((t) => t.classList.remove("active"));
        timeEl.classList.add("active");
        this._updateReviewData();
    }

    /* ─── Step Transitions ─── */

    _onToStep2() {
        const activeTime = this.el.querySelector(".sv-res-time.active");
        if (!activeTime) {
            showRequestError(this.el, "Please select an available time slot.");
            return;
        }
        if (this.step1) this.step1.style.display = "none";
        if (this.step2) this.step2.style.display = "block";
        if (this.line2) this.line2.classList.add("active");
        this._updateReviewData();
    }

    _onBackToStep1() {
        if (this.step2) this.step2.style.display = "none";
        if (this.step1) this.step1.style.display = "block";
        if (this.line2) this.line2.classList.remove("active");
    }

    _validateGuestField(input) {
        const value = input.value.trim();
        let message = "";
        if (input.required && !value) {
            message = input.id === "resEmail" ? "Enter your email address." : "Enter your first name.";
        } else if (input.type === "email" && value &&
                   (input.validity.typeMismatch || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))) {
            message = "Enter a valid email address.";
        } else if (input.maxLength > 0 && value.length > input.maxLength) {
            message = `Use at most ${input.maxLength} characters.`;
        } else if (["resFirstName", "resLastName"].includes(input.id)) {
            const first = this.el.querySelector("#resFirstName").value.trim();
            const last = this.el.querySelector("#resLastName").value.trim();
            if (`${first} ${last}`.trim().length > 200) message = "Use at most 200 characters for your full name.";
        }
        const errorId = `${input.id}Error`;
        let feedback = this.el.querySelector(`#${errorId}`);
        if (!feedback) {
            feedback = document.createElement("p");
            feedback.id = errorId;
            feedback.className = "sv-field-error";
            feedback.setAttribute("aria-live", "polite");
            input.after(feedback);
            input.setAttribute("aria-describedby", errorId);
        }
        feedback.textContent = message;
        feedback.hidden = !message;
        input.classList.toggle("sv-input-invalid", Boolean(message));
        if (message) input.setAttribute("aria-invalid", "true");
        else input.removeAttribute("aria-invalid");
        return !message;
    }

    _onGuestInput(ev) {
        if (ev.target.hasAttribute("aria-describedby")) this._validateGuestField(ev.target);
        if (["resFirstName", "resLastName"].includes(ev.target.id)) {
            this.el.querySelectorAll("#resFirstName[aria-describedby], #resLastName[aria-describedby]")
                .forEach(input => this._validateGuestField(input));
        }
    }

    _onToStep3() {
        this.el.querySelectorAll(".sv-request-error").forEach(error => error.remove());
        const fields = [...this.step2.querySelectorAll(".sv-res-input")];
        const invalid = fields.filter(input => !this._validateGuestField(input));
        if (invalid.length) {
            invalid[0].focus();
            return;
        }
        this._updateReviewData();
        if (this.step2) this.step2.style.display = "none";
        if (this.step3) this.step3.style.display = "block";
        if (this.line3) this.line3.classList.add("active");
    }

    _onBackToStep2() {
        if (this.step3) this.step3.style.display = "none";
        if (this.step2) this.step2.style.display = "block";
        if (this.line3) this.line3.classList.remove("active");
    }

    async _onToStep4() {
        if (this.submitting) return;
        this.submitting = true;
        const year = this.selectedDate.getFullYear();
        const month = String(this.selectedDate.getMonth() + 1).padStart(2, "0");
        const day = String(this.selectedDate.getDate()).padStart(2, "0");
        const dateVal = `${year}-${month}-${day}`;

        const activeTime = this.el.querySelector(".sv-res-time.active");
        const timeVal = activeTime ? activeTime.textContent.trim() : "";
        const activeGuests = this.el.querySelector(".sv-res-step.active");
        const guests = activeGuests ? (activeGuests.getAttribute("data-guests") || "2") : "2";

        const firstName = this.el.querySelector("#resFirstName")?.value.trim() || "";
        const lastName = this.el.querySelector("#resLastName")?.value.trim() || "";
        const email = this.el.querySelector("#resEmail")?.value.trim() || "";
        const phone = this.el.querySelector("#resPhone")?.value.trim() || "";
        const notes = this.el.querySelector("#resNotes")?.value.trim() || "";

        const data = {
            csrf_token: document.querySelector("#savoraCsrf")?.value,
            name: `${firstName} ${lastName}`.trim(),
            email,
            phone,
            date: dateVal,
            time: timeVal,
            party_size: guests,
            notes,
        };

        try {
            const res = await this.waitFor(rpc("/reservations/submit", data));
            if (res && res.error) {
                showRequestError(this.el, "Error: " + res.error);
            } else if (res?.success) {
                this.el.querySelector("#confirmReferenceVal").textContent = res.reference;
                if (this.step3) this.step3.style.display = "none";
                if (this.step4) this.step4.style.display = "block";
            }
        } catch (e) {
            showRequestError(this.el, "Unable to submit your reservation. Please try again.");
        } finally {
            this.submitting = false;
        }
    }

    _updateReviewData() {
        const monthNames = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"
        ];
        const day = this.selectedDate.getDate();
        const month = monthNames[this.selectedDate.getMonth()];
        const year = this.selectedDate.getFullYear();

        const activeTime = this.el.querySelector(".sv-res-time.active");
        const time = activeTime ? activeTime.textContent.trim() : "Select a time";

        const activeStep = this.el.querySelector(".sv-res-step.active");
        const guests = activeStep ? activeStep.textContent.trim() : "2";

        const firstName = this.el.querySelector("#resFirstName")?.value.trim() || "";
        const lastName = this.el.querySelector("#resLastName")?.value.trim() || "";
        const email = this.el.querySelector("#resEmail")?.value.trim() || "";
        const phone = this.el.querySelector("#resPhone")?.value.trim() || "";
        const notes = this.el.querySelector("#resNotes")?.value.trim() || "None";

        const fullDate = `${month} ${day}, ${year}`;

        const setText = (selector, val) => {
            this.el.querySelectorAll(selector).forEach((el) => {
                el.textContent = val;
            });
        };

        setText("#resReviewDate, #reviewDateVal, #confirmDateVal", fullDate);
        setText("#resReviewTime, #reviewTimeVal, #confirmTimeVal", time);

        const guestLabel = activeStep && activeStep.getAttribute("data-guests") === "9"
            ? "9+ Guests"
            : `${guests} Guests`;
        setText("#resReviewGuests, #reviewGuestsVal, #confirmGuestsVal", guestLabel);
        setText("#reviewNameVal, #confirmNameVal", `${firstName} ${lastName}`.trim());
        setText("#reviewEmailVal", email);
        setText("#reviewPhoneVal", phone);
        setText("#reviewNotesVal", notes);
    }
}

registry.category("public.interactions").add("theme_savora_restaurant.theme", SavoraTheme);
registry.category("public.interactions").add("theme_savora_restaurant.reservations", SavoraReservations);

class SavoraFilters extends Interaction {
    static selector = ".sv-shop-wrapper";
    dynamicContent = {
        ".rs-section-btn": {"t-on-click": this.toggleSection},
        "[data-sv-submit]": {"t-on-change": this.submitFilter},
        "[data-sv-navigate]": {"t-on-change": this.navigateFilter},
    };
    start() {
        this.el.querySelectorAll(".rs-section-btn, .rs-section-body").forEach(el => el.classList.add("rs-open"));
    }
    toggleSection(ev) {
        const button = ev.target.closest(".rs-section-btn");
        const body = document.getElementById(button.dataset.rsTarget);
        if (body) button.classList.toggle("rs-open", body.classList.toggle("rs-open"));
    }
    submitFilter(ev) {
        if (ev.target.dataset.svSubmit === "always" || window.innerWidth > 991) ev.target.form.requestSubmit();
    }
    navigateFilter(ev) {
        const link = ev.target.closest("a");
        if (link) window.location.assign(link.href);
    }
}
registry.category("public.interactions").add("theme_savora_restaurant.filters", SavoraFilters);
