/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/**
 * CoffeeShopTheme Interaction
 * Handles testimonial carousel, heart toggle, and date pickers.
 */
export class CoffeeShopTheme extends Interaction {
    static selector = "#wrapwrap";

    dynamicContent = {
        ".js_slide_next": {
            "t-on-click": this._onNextSlide,
        },
        ".js_slide_prev": {
            "t-on-click": this._onPrevSlide,
        },
        ".like": {
            "t-on-click": this._onToggleLike,
        },
        'a[href^="#"]': {
            "t-on-click": this._onSmoothScroll,
        },
    };

    start() {
        this.currentSlide = 0;
        this.slides = this.el.querySelectorAll(".coffee-slide");
        this._initDateDefaults();
    }

    _initDateDefaults() {
        const dateInputs = this.el.querySelectorAll('input[type="date"]');
        const today = new Date().toISOString().split("T")[0];
        dateInputs.forEach((input) => {
            if (!input.value) {
                input.value = today;
            }
            input.min = today;
        });
    }

    _onNextSlide(ev) {
        if (ev) ev.preventDefault();
        this.slides = this.el.querySelectorAll(".coffee-slide");
        if (!this.slides.length) return;
        this.currentSlide = (this.currentSlide + 1) % this.slides.length;
        this._showSlide(this.currentSlide);
    }

    _onPrevSlide(ev) {
        if (ev) ev.preventDefault();
        this.slides = this.el.querySelectorAll(".coffee-slide");
        if (!this.slides.length) return;
        this.currentSlide = (this.currentSlide - 1 + this.slides.length) % this.slides.length;
        this._showSlide(this.currentSlide);
    }

    _showSlide(index) {
        this.slides.forEach((slide, i) => {
            slide.style.display = i === index ? "block" : "none";
            slide.classList.toggle("active", i === index);
        });
    }

    _onToggleLike(ev) {
        ev.preventDefault();
        const icon = ev.currentTarget;
        icon.classList.toggle("fa-solid");
        icon.classList.toggle("text-danger");
    }

    _onSmoothScroll(ev) {
        const href = ev.currentTarget.getAttribute("href");
        if (!href || href === "#" || href.length < 2) return;
        const target = document.getElementById(href.slice(1));
        if (target) {
            ev.preventDefault();
            target.scrollIntoView({ behavior: "smooth", block: "start" });
        }
    }
}

/**
 * CoffeeShopBooking Interaction
 * Submits table booking via JSON-RPC and provides dynamic feedback.
 */
export class CoffeeShopBooking extends Interaction {
    static selector = ".js_coffee_booking_form";

    dynamicContent = {
        _root: {
            "t-on-submit": this._onSubmitBooking,
        },
    };

    async _onSubmitBooking(ev) {
        ev.preventDefault();
        const form = this.el;
        const btn = form.querySelector(".js_booking_submit_btn");
        const alertEl = form.querySelector(".js_booking_alert");
        const msgEl = form.querySelector(".js_booking_msg");

        const name = form.querySelector("#inputBookingName")?.value.trim();
        const email = form.querySelector("#inputBookingEmail")?.value.trim();
        const phone = form.querySelector("#inputBookingPhone")?.value.trim();
        const persons = form.querySelector("#inputBookingPerson")?.value || 2;
        const tables = form.querySelector("#inputBookingTable")?.value || 1;
        const date = form.querySelector("#inputBookingDate")?.value;
        const time = form.querySelector("#inputBookingTime")?.value || "10:00 AM";

        if (!name || !email || !phone || !date) {
            if (alertEl && msgEl) {
                alertEl.classList.remove("d-none", "alert-success");
                alertEl.classList.add("alert-danger");
                msgEl.textContent = "Please fill in all required fields.";
            }
            return;
        }

        const originalBtnText = btn ? btn.textContent : "Reserve";
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Reserving Table...";
        }

        try {
            const res = await this.waitFor(rpc("/coffee/book_table/submit", {
                name,
                email,
                phone,
                persons,
                tables,
                date,
                time,
            }));

            if (res && res.success) {
                if (alertEl && msgEl) {
                    alertEl.classList.remove("d-none", "alert-danger");
                    alertEl.classList.add("alert-success");
                    msgEl.textContent = res.message || `Table reserved! Reference: ${res.booking_ref}`;
                }
                form.reset();
                const dateInput = form.querySelector("#inputBookingDate");
                if (dateInput) {
                    dateInput.value = new Date().toISOString().split("T")[0];
                }
            } else {
                if (alertEl && msgEl) {
                    alertEl.classList.remove("d-none", "alert-success");
                    alertEl.classList.add("alert-danger");
                    msgEl.textContent = res?.error || "Reservation could not be processed. Please try again.";
                }
            }
        } catch (e) {
            if (alertEl && msgEl) {
                alertEl.classList.remove("d-none", "alert-success");
                alertEl.classList.add("alert-danger");
                msgEl.textContent = "Failed to submit booking: " + (e.message || e);
            }
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = originalBtnText;
            }
        }
    }
}

registry.category("public.interactions").add("theme_coffee_shop.theme", CoffeeShopTheme);
registry.category("public.interactions").add("theme_coffee_shop.booking", CoffeeShopBooking);
