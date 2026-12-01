/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

publicWidget.registry.VeloraNewsletterForm = publicWidget.Widget.extend({
    selector: "#newsletterForm",

    events: {
        submit: "_onSubmit",
        "input #newsletterEmail": "_onEmailInput",
    },

    /**
     * @override
     */
    start() {
        this.emailInput = this.el.querySelector("#newsletterEmail");
        this.message = this.el.parentElement.querySelector("#formMessage");

        return this._super(...arguments);
    },

    // ============ EVENT HANDLERS ============

    _onSubmit(ev) {
        ev.preventDefault();
        if (!this.emailInput || !this.message) return;

        const email = (this.emailInput.value || "").trim();

        if (!email) {
            this._setMessage("Please enter your email address.", "error");
            this.emailInput.setAttribute("aria-invalid", "true");
            this.emailInput.focus();
            return;
        }

        if (!EMAIL_RE.test(email)) {
            this._setMessage("Please enter a valid email address.", "error");
            this.emailInput.setAttribute("aria-invalid", "true");
            this.emailInput.focus();
            return;
        }

        this.emailInput.removeAttribute("aria-invalid");
        this._setMessage("Thank you for joining the Velora Circle.", "success");
        this.el.reset();
    },

    _onEmailInput() {
        if (!this.emailInput || !this.message) return;

        this.emailInput.removeAttribute("aria-invalid");
        this._setMessage("", null);
    },

    // ============ HELPERS ============

    _setMessage(text, state) {
        this.message.textContent = text;
        this.message.classList.remove("error", "success");
        if (state) this.message.classList.add(state);
    },
});

export default publicWidget.registry.VeloraNewsletterForm;