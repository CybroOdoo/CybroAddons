import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/** Best Deal snippet: loads the product, runs the countdown, handles "Buy now". */
export class BestDeal extends Interaction {
    static selector = ".best_deal";
    dynamicContent = {
        // Delegated: the product markup is inserted after the interaction starts.
        _root: { "t-on-click": this.onClick },
    };

    async willStart() {
        this.html = await rpc("/get_product", {});
        this.endDate = await rpc("/get_countdown", {});
    }

    start() {
        if (this.html) {
            this.el.innerHTML = this.html;
        }
        if (this.endDate) {
            const end = new Date(this.endDate).getTime();
            this.renderCountdown(end);
            const id = setInterval(() => this.renderCountdown(end), 1000);
            this.registerCleanup(() => clearInterval(id));
        }
    }

    renderCountdown(end) {
        const countdownEl = this.el.querySelector("#countdown");
        if (!countdownEl) {
            return;
        }
        let left = Math.max(0, (end - Date.now()) / 1000);
        const days = Math.floor(left / 86400);
        left %= 86400;
        const hours = Math.floor(left / 3600);
        left %= 3600;
        const minutes = Math.floor(left / 60);
        const seconds = Math.floor(left % 60);
        countdownEl.innerHTML =
            `<span class="days">${days} <label>Days</label></span>` +
            `<span class="hours">${hours} <label>Hours</label></span>` +
            `<span class="minutes">${minutes} <label>Minutes</label></span>` +
            `<span class="seconds">${seconds} <label>Seconds</label></span>`;
    }

    async onClick(ev) {
        const button = ev.target.closest(".btn-buy-now");
        if (!button) {
            return;
        }
        ev.preventDefault();
        const { productId, productTemplateId } = button.dataset;
        await this.waitFor(
            this.services.cart.add({
                productTemplateId: parseInt(productTemplateId),
                productId: parseInt(productId),
                quantity: 1,
            })
        );
    }
}

registry.category("public.interactions").add("theme_blast.best_deal", BestDeal);
