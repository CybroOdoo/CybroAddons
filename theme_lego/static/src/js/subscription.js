/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";

const EMAIL_REGEX = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

/** Footer newsletter form. */
export class LegoSubscribe extends Interaction {
    static selector = "#wrapwrap";
    dynamicContent = {
        ".subscribe-btn": { "t-on-click": this.onClickSubscribe },
    };

    async onClickSubscribe(ev) {
        const button = ev.currentTarget;
        const group = button.parentElement;
        const input = group.querySelector("input");
        const warning = group.parentElement.querySelector(".warning");
        const showWarning = (text) => {
            if (warning) {
                warning.textContent = text;
                warning.style.display = "block";
            }
        };
        input.classList.remove("is-invalid");

        if (!EMAIL_REGEX.test(input.value)) {
            input.classList.add("is-invalid");
            showWarning("Enter a valid email.");
            return;
        }
        const subscribed = await this.waitFor(
            rpc("/newsletter_subscription", { email: input.value })
        );
        if (subscribed) {
            if (warning) {
                warning.style.display = "none";
            }
            input.style.pointerEvents = "none";
            button.style.setProperty("background-color", "green", "important");
            button.textContent = "THANKS";
        } else {
            showWarning("Already subscribed to the newsletter.");
        }
    }
}

registry.category("public.interactions").add("theme_lego.subscribe", LegoSubscribe);
