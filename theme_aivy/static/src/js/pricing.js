/**
 * Aivy pricing: monthly / yearly billing switch and cursor sheen of the
 * plan cards.
 *
 * The amount typed in each plan is the monthly price. The yearly amount is the
 * "Yearly Price" builder option of the plan (data-yearly-price) or, when it is
 * empty, computed from the "Yearly Discount" option (data-discount). The billing
 * notes come from the "Monthly Note" / "Yearly Note" options and the period
 * shown on page load is the "Default Period" option.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AivyPricing extends Interaction {
    static selector = ".s_aivy_pricing";
    dynamicContent = {
        ".s_aivy_pricing_switch_btn": {
            "t-on-click": this.onSwitchClick,
            "t-att-class": (el) => ({ active: el.dataset.period === this.period }),
            "t-att-aria-pressed": (el) => String(el.dataset.period === this.period),
        },
        ".s_aivy_plan_amount": {
            "t-out": (el) => this.formatAmount(el),
        },
        ".s_aivy_plan_note": {
            "t-out": (el) => this.getNote(el),
        },
        ".s_aivy_plan": {
            "t-on-mousemove": this.onPlanMouseMove,
        },
    };

    setup() {
        const dataset = this.el.dataset;
        const discount = parseFloat(dataset.discount);
        this.discount = Number.isFinite(discount) ? Math.min(Math.max(discount, 0), 100) : 0;
        this.period = dataset.defaultPeriod === "yearly" ? "yearly" : "monthly";
        this.monthlyAmounts = new Map();
        this.monthlyNotes = new Map();
        for (const amountEl of this.el.querySelectorAll(".s_aivy_plan_amount")) {
            this.monthlyAmounts.set(amountEl, amountEl.textContent.trim());
        }
        for (const noteEl of this.el.querySelectorAll(".s_aivy_plan_note")) {
            this.monthlyNotes.set(noteEl, noteEl.textContent.trim());
        }
        if (this.el.classList.contains("s_aivy_pricing_no_switch")) {
            this.period = "monthly";
        }
        this.registerCleanup(() => {
            for (const planEl of this.el.querySelectorAll(".s_aivy_plan")) {
                planEl.style.removeProperty("--s-aivy-plan-mx");
                planEl.style.removeProperty("--s-aivy-plan-my");
            }
        });
    }

    /**
     * @param {MouseEvent} ev
     */
    onSwitchClick(ev) {
        this.period = ev.currentTarget.dataset.period === "yearly" ? "yearly" : "monthly";
    }

    /**
     * Moves the light sheen of the card under the cursor.
     *
     * @param {MouseEvent} ev
     */
    onPlanMouseMove(ev) {
        const planEl = ev.currentTarget;
        const rect = planEl.getBoundingClientRect();
        planEl.style.setProperty("--s-aivy-plan-mx", `${ev.clientX - rect.left}px`);
        planEl.style.setProperty("--s-aivy-plan-my", `${ev.clientY - rect.top}px`);
    }

    /**
     * Returns the amount to display for the current period. Amounts that are
     * not plain numbers (e.g. "Custom") are left untouched.
     *
     * @param {HTMLElement} amountEl
     * @returns {string}
     */
    formatAmount(amountEl) {
        const monthly = this.monthlyAmounts.get(amountEl) || "";
        if (this.period !== "yearly") {
            return monthly;
        }
        const yearlyPrice = amountEl.closest(".s_aivy_plan")?.dataset.yearlyPrice?.trim();
        if (yearlyPrice) {
            return yearlyPrice;
        }
        const value = parseFloat(monthly.replace(/[^\d.]/g, ""));
        if (!Number.isFinite(value)) {
            return monthly;
        }
        const yearly = Math.round(value * (1 - this.discount / 100));
        return monthly.includes(",") ? yearly.toLocaleString("en-US") : String(yearly);
    }

    /**
     * @param {HTMLElement} noteEl
     * @returns {string}
     */
    getNote(noteEl) {
        if (this.period === "yearly") {
            return this.el.dataset.noteYearly || this.monthlyNotes.get(noteEl) || "";
        }
        return this.monthlyNotes.get(noteEl) || "";
    }
}

registry.category("public.interactions").add("theme_aivy.pricing", AivyPricing);
