import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/**
 * Order page: 3-step enquiry & order wizard.
 *
 * Dynamically validates steps, connects to /bakehouse/order/submit via RPC,
 * creates a backend bakehouse.order record, and renders the dynamic confirmation.
 */
export class BakehouseOrderWizard extends Interaction {
    static selector = ".js-order-form";

    setup() {
        this.panel = this.el.closest(".form-panel");
        this.steps = [...this.el.querySelectorAll(".step")];
        this.stepItems = this.panel
            ? [...this.panel.querySelectorAll(".stepper-list li")]
            : [];
        this.bar = this.panel ? this.panel.querySelector(".js-step-bar") : null;
        this.stepNum = this.el.querySelector(".js-step-num");
        this.current = 1;
        this.timers = [];
        this.reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        this.isSubmitting = false;
    }

    start() {
        if (!this.steps.length) {
            return;
        }

        // Earliest pickup date is tomorrow.
        const date = this.el.querySelector('input[type="date"]');
        if (date) {
            const d = new Date();
            d.setDate(d.getDate() + 1);
            date.min = d.toISOString().split("T")[0];
        }

        for (const radio of this.el.querySelectorAll('input[type="radio"]')) {
            this.addListener(radio, "change", () => this.onOccasion(radio));
        }
        for (const field of this.el.querySelectorAll(".field")) {
            const input = field.querySelector("input, select, textarea");
            if (!input) {
                continue;
            }
            this.addListener(input, "blur", () => {
                if (input.value) {
                    this.validateField(field);
                }
            });
            this.addListener(input, "input", () => {
                if (field.classList.contains("is-invalid")) {
                    this.validateField(field);
                }
            });
        }

        const next = this.el.querySelector(".js-next");
        const prev = this.el.querySelector(".js-prev");
        if (next) {
            this.addListener(next, "click", () => {
                if (this.validateStep(this.current)) {
                    this.show(this.current + 1, false);
                }
            });
        }
        if (prev) {
            this.addListener(prev, "click", () => {
                if (this.current > 1) {
                    this.show(this.current - 1, true);
                }
            });
        }

        // Enter moves forward instead of submitting early.
        this.addListener(this.el, "keydown", (ev) => {
            if (ev.key === "Enter" && ev.target.tagName === "INPUT" && this.current < this.steps.length) {
                ev.preventDefault();
                next?.click();
            }
        });

        // Submit listener for final step
        this.addListener(this.el, "submit", (ev) => this.onSubmit(ev));

        // Restart listener
        if (this.panel) {
            const restart = this.panel.querySelector(".js-restart");
            if (restart) {
                this.addListener(restart, "click", () => this.onRestart());
            }
        }

        this.show(1, false);
        this.prefillMenuProduct();
        this.registerCleanup(() => this.timers.forEach(clearTimeout));
    }

    async prefillMenuProduct() {
        const productId = new URLSearchParams(window.location.search).get("product_id");
        if (!productId || !/^\d+$/.test(productId)) {
            return;
        }
        try {
            const product = await rpc("/bakehouse/product-info", { product_id: Number(productId) });
            if (!product?.name || !this.el.isConnected) {
                return;
            }
            const pickup = this.el.querySelector('input[name="type"][value="Everyday pickup"]');
            const details = this.el.querySelector('textarea[name="message"]');
            if (pickup && details) {
                details.value = `I'd like to order ${product.name}`;
                pickup.checked = true;
                pickup.dispatchEvent(new Event("change", { bubbles: true }));
            }
        } catch {
            // Product prefill is optional; the customer can still enter details.
        }
    }

    later(fn, ms) {
        const id = setTimeout(fn, ms);
        this.timers.push(id);
        return id;
    }

    validateField(field) {
        const input = field.querySelector("input, select, textarea");
        if (!input) {
            return true;
        }
        let ok = input.checkValidity();
        if (input.type === "date" && input.value) {
            const today = new Date().toISOString().split("T")[0];
            if (input.value <= today) {
                ok = false;
            }
        }
        field.classList.toggle("is-invalid", !ok);
        input.setAttribute("aria-invalid", ok ? "false" : "true");
        return ok;
    }

    validateStep(n) {
        const step = this.steps[n - 1];
        if (!step) {
            return false;
        }
        const radios = step.querySelectorAll('input[type="radio"]');
        if (radios.length) {
            const picked = step.querySelector('input[type="radio"]:checked');
            step.classList.toggle("has-error", !picked);
            if (!picked) {
                radios[0].focus();
            }
            return !!picked;
        }
        const invalid = [...step.querySelectorAll(".field")].filter(
            (f) => !this.validateField(f)
        );
        if (invalid.length) {
            invalid[0].querySelector("input, select, textarea")?.focus();
        }
        return !invalid.length;
    }

    show(n, back) {
        this.current = n;
        this.el.setAttribute("data-current", n);
        this.el.classList.toggle("is-back", !!back);
        this.steps.forEach((s, i) => s.classList.toggle("is-active", i === n - 1));
        this.stepItems.forEach((li, i) => {
            li.classList.toggle("is-current", i === n - 1);
            li.classList.toggle("is-done", i < n - 1);
        });
        if (this.bar) {
            this.bar.style.width = `${(n / this.steps.length) * 100}%`;
        }
        if (this.stepNum) {
            this.stepNum.textContent = n;
        }
        const first = this.steps[n - 1]?.querySelector('input:not([type="radio"]), textarea');
        if (first && back === false) {
            this.later(() => first.focus({ preventScroll: true }), 350);
        }
        if (this.panel && this.panel.getBoundingClientRect().top < 0) {
            this.panel.scrollIntoView({
                behavior: this.reduceMotion ? "auto" : "smooth",
                block: "start",
            });
        }
    }

    onOccasion(radio) {
        this.steps[0].classList.remove("has-error");
        const qty = this.el.querySelector(".js-qty-label");
        const hint = this.el.querySelector(".js-hint");
        if (qty && radio.dataset.qty) {
            qty.textContent = radio.dataset.qty;
        }
        if (hint && radio.dataset.hint) {
            hint.textContent = radio.dataset.hint;
        }
        // Picking a tile moves straight on — one less click.
        this.later(() => {
            if (this.current === 1) {
                this.show(2, false);
            }
        }, 380);
    }

    async onSubmit(ev) {
        ev.preventDefault();
        if (this.current < this.steps.length) {
            this.el.querySelector(".js-next")?.click();
            return;
        }
        if (!this.validateStep(this.current) || this.isSubmitting) {
            return;
        }

        const submitBtn = this.el.querySelector('.js-submit');
        const originalText = submitBtn ? submitBtn.textContent : '';
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';
        }
        this.isSubmitting = true;

        const formData = new FormData(this.el);
        const payload = {
            csrf_token: odoo.csrf_token,
            occasion: formData.get('occasion') || formData.get('type') || '',
            date: formData.get('date') || formData.get('pickup_date') || '',
            quantity: formData.get('qty') || formData.get('quantity') || '1',
            description: formData.get('description') || formData.get('message') || formData.get('items_description') || '',
            contact_name: formData.get('contact_name') || formData.get('name') || formData.get('partner_name') || '',
            email: formData.get('email') || formData.get('email_from') || formData.get('partner_email') || '',
            phone: formData.get('phone') || formData.get('partner_phone') || '',
        };

        try {
            const res = await rpc("/bakehouse/order/submit", payload);
            if (res && res.status === 'success') {
                this.renderSuccess(res);
            } else {
                this.services.notification.add(
                    res?.message || 'Please check your order details and try again.',
                    { type: 'danger' }
                );
            }
        } catch {
            this.services.notification.add(
                'We could not submit your order. Please try again.',
                { type: 'danger' }
            );
        } finally {
            this.isSubmitting = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = originalText;
            }
        }
    }

    renderSuccess(data) {
        if (!this.panel) {
            return;
        }
        const nameEl = this.panel.querySelector(".js-success-name");
        if (nameEl) {
            nameEl.textContent = (data.contact_name || "").split(" ")[0] || "friend";
        }

        const summary = this.panel.querySelector(".js-summary");
        if (summary) {
            summary.innerHTML = "";
            const rows = [
                ["Order Reference", data.order_ref || ""],
                ["Category", data.occasion_label || data.occasion || ""],
                ["Pickup Date", data.pickup_date || ""],
                ["Quantity", String(data.quantity || "1")],
                ["Confirmation Sent To", data.email || ""],
            ];
            for (const [dtText, ddText] of rows) {
                if (!ddText) continue;
                const row = document.createElement("div");
                const dt = document.createElement("dt");
                const dd = document.createElement("dd");
                dt.textContent = dtText;
                dd.textContent = ddText;
                row.appendChild(dt);
                row.appendChild(dd);
                summary.appendChild(row);
            }
        }

        const successPanel = this.panel.querySelector(".form-success");
        if (successPanel) {
            successPanel.classList.remove("d-none");
        }
        this.panel.classList.add("is-sent");
        this.panel.scrollIntoView({
            behavior: this.reduceMotion ? "auto" : "smooth",
            block: "center",
        });
    }

    onRestart() {
        this.el.reset();
        for (const f of this.el.querySelectorAll(".is-invalid")) {
            f.classList.remove("is-invalid");
        }
        const successPanel = this.panel?.querySelector(".form-success");
        if (successPanel) {
            successPanel.classList.add("d-none");
        }
        this.panel?.classList.remove("is-sent");
        this.show(1, true);
    }
}

registry
    .category("public.interactions")
    .add("theme_bakehouse.order_wizard", BakehouseOrderWizard);
