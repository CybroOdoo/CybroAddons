/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class ChefNewsletter extends Interaction {
    static selector = ".footer";
    dynamicContent = {
        ".subscribe-btn": { "t-on-click": this.subscribe },
    };

    async subscribe(ev) {
        ev.preventDefault();
        const button = ev.currentTarget;
        const wrapper = button.closest(".wrapper");
        const input = wrapper.querySelector("input");
        const warning = wrapper.querySelector(".warning");
        const showError = message => {
            warning.textContent = message;
            warning.style.display = "block";
            warning.setAttribute("role", "alert");
        };
        input.classList.remove("is-invalid");
        if (!input.value.trim() || !input.checkValidity()) {
            input.classList.add("is-invalid");
            input.focus();
            showError("Enter a valid email address.");
            return;
        }
        if (this.submitting || input.readOnly) return;
        this.submitting = true;
        try {
            const result = await this.waitFor(rpc("/subscribe_newsletter", { email: input.value.trim() }));
            if (result.error) {
                showError(result.error);
            } else if (result.success) {
                warning.style.display = "none";
                input.readOnly = true;
                button.textContent = "THANKS";
                button.classList.add("chef-subscribed");
                button.setAttribute("aria-disabled", "true");
            }
        } catch {
            showError("Unable to subscribe. Please try again.");
        } finally {
            this.submitting = false;
        }
    }
}

registry.category("public.interactions").add("theme_the_chef.newsletter", ChefNewsletter);
