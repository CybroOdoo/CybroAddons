/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class RozzSubscribe extends Interaction {
    static selector = ".rozz-newsletter-form";

    start() {
        if (
            this.el.isContentEditable ||
            this.el.closest("[contenteditable='true']") ||
            document.body.classList.contains("editor_enable")
        ) {
            return;
        }

        this._onSubmit = async (ev) => {
            ev.preventDefault();
            const inputEl = this.el.querySelector("input[name='email_from']");
            const resultEl = this.el.querySelector(".form-result");
            const submitBtn = this.el.querySelector("button[type='submit']");
            const email = inputEl ? inputEl.value.trim() : "";

            if (!email || !inputEl.checkValidity()) {
                this._showResult(resultEl, "Please enter a valid email address.", false);
                return;
            }

            if (submitBtn) {
                submitBtn.disabled = true;
            }

            try {
                const formData = new FormData();
                formData.append("email_from", email);
                if (window.odoo && window.odoo.csrf_token) {
                    formData.append("csrf_token", window.odoo.csrf_token);
                }
                const response = await fetch(
                    this.el.getAttribute("action") || "/cts_theme_rozz/subscribe",
                    {
                        method: "POST",
                        headers: {
                            "X-Requested-With": "XMLHttpRequest",
                        },
                        body: formData,
                    }
                );
                const data = await response.json();
                if (response.ok && data.success) {
                    this._showResult(resultEl, data.message || "Thank you for subscribing!", true);
                    this.el.reset();
                } else {
                    this._showResult(
                        resultEl,
                        data.message || "Unable to subscribe. Please try again.",
                        false
                    );
                }
            } catch {
                this._showResult(
                    resultEl,
                    "Unable to subscribe right now. Please try again.",
                    false
                );
            } finally {
                if (submitBtn) {
                    submitBtn.disabled = false;
                }
            }
        };

        this.el.addEventListener("submit", this._onSubmit);
    }

    _showResult(resultEl, message, isSuccess) {
        if (!resultEl) {
            return;
        }
        resultEl.textContent = message;
        resultEl.classList.remove("validation-success", "validation-danger");
        resultEl.classList.add(isSuccess ? "validation-success" : "validation-danger");
    }

    destroy() {
        if (this._onSubmit) {
            this.el.removeEventListener("submit", this._onSubmit);
        }
        super.destroy();
    }
}

registry
    .category("public.interactions")
    .add("cts_theme_rozz.subscribe", RozzSubscribe);

