/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

const EMAIL_REGEX = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

/**
 * Shared behaviour of the two subscribe sections (home page and landing page).
 * User input is always inserted as text, never as HTML.
 */
class DivaSubscribe extends Interaction {
    static submitSelector = "";
    static invalidColor = "#535353";
    static clearOnSuccess = false;

    get dynamicContent() {
        return {
            [this.constructor.submitSelector]: { "t-on-click.prevent": this.onSubmit },
        };
    }

    setMessage(color, parts) {
        const message = this.el.querySelector("#demo");
        if (!message) {
            return;
        }
        message.style.color = color;
        message.style.padding = "8px 0px";
        message.replaceChildren(...parts);
    }

    icon(name) {
        const icon = document.createElement("i");
        icon.className = "oi";
        icon.dataset.icon = name;
        return icon;
    }

    strong(text) {
        const strong = document.createElement("strong");
        strong.textContent = text;
        return strong;
    }

    onSubmit() {
        const input = this.el.querySelector("#textEmail");
        const email = input ? input.value : "";
        const checked = this.el.querySelector('input[name="radio"]:checked');
        const action = checked ? checked.parentElement.textContent.trim().toLowerCase() : "";

        if (!EMAIL_REGEX.test(email)) {
            this.setMessage(this.constructor.invalidColor, [
                document.createTextNode(`The email you entered isn't valid: ${email}`),
            ]);
            return;
        }
        if (action.includes("un")) {
            this.setMessage("#d9534f", [
                this.icon("arrow_back"),
                document.createTextNode(" "),
                this.strong("Unsubscribed"),
                document.createTextNode(` successfully: ${email}`),
            ]);
        } else {
            this.setMessage("#50449c", [
                this.icon("arrow_forward"),
                document.createTextNode(" "),
                this.strong("Thank you"),
                document.createTextNode(` You subscribed successfully: ${email}`),
            ]);
        }
        if (this.constructor.clearOnSuccess && input) {
            input.value = "";
        }
    }
}

export class DivaIndexSubscribe extends DivaSubscribe {
    static selector = ".subscribe";
    static submitSelector = ".submit_index_mail";
}

export class DivaLandingSubscribe extends DivaSubscribe {
    static selector = ".land_subscribe";
    static submitSelector = ".submit_mail";
    static invalidColor = "#e74c3c";
    static clearOnSuccess = true;
}

registry.category("public.interactions").add("theme_diva.index_subscribe", DivaIndexSubscribe);
registry.category("public.interactions").add("theme_diva.landing_subscribe", DivaLandingSubscribe);
