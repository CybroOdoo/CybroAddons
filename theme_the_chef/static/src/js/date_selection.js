/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ChefBookingDate extends Interaction {
    static selector = ".booking";

    start() {
        const input = this.el.querySelector('input[name="date"]');
        if (input) {
            const today = new Date();
            input.min = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
        }
    }
}

registry.category("public.interactions").add("theme_the_chef.booking_date", ChefBookingDate);
