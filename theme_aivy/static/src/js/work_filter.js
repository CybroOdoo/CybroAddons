/**
 * Aivy work filter: filters the projects of the portfolio grid by category.
 *
 * The filter buttons and their counts are built from the "Category" builder
 * option of each project (data-category), so they always match the grid.
 * The label of the "all" filter is the "All Label" option of the section and
 * the "Filter Order" option (data-category-order) lists the categories to show
 * first.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class AivyWorkFilter extends Interaction {
    static selector = ".s_aivy_work_filter";
    dynamicContent = {
        ".s_aivy_work_filter_btn": {
            "t-on-click": this.onFilterClick,
            "t-att-class": (el) => ({ active: el.dataset.filter === this.activeFilter }),
            "t-att-aria-pressed": (el) => String(el.dataset.filter === this.activeFilter),
        },
        ".s_aivy_work_filter_item": {
            "t-att-class": (el) => ({ s_aivy_work_filter_hidden: !this.isShown(el) }),
        },
        ".s_aivy_work_filter_count": {
            "t-out": () => this.getCountLabel(),
        },
    };

    setup() {
        this.barEl = this.el.querySelector(".s_aivy_work_filter_bar");
        this.itemEls = [...this.el.querySelectorAll(".s_aivy_work_filter_item")];
        this.activeFilter = "all";
    }

    start() {
        if (this.barEl) {
            this.renderAt("theme_aivy.WorkFilterButtons", { filters: this.getFilters() }, this.barEl);
            // The buttons did not exist yet when the content was first updated.
            this.updateContent();
        }
    }

    /**
     * Returns the "all" filter followed by one filter per category: first the
     * categories of the "Filter Order" option, then the others in the order
     * they first appear in the grid.
     *
     * @returns {Object[]}
     */
    getFilters() {
        const counts = new Map();
        for (const itemEl of this.itemEls) {
            const category = this.getCategory(itemEl);
            if (category) {
                counts.set(category, (counts.get(category) || 0) + 1);
            }
        }
        const order = (this.el.dataset.categoryOrder || "")
            .split(",")
            .map((label) => label.trim())
            .filter((label) => counts.has(label));
        const labels = [...new Set([...order, ...counts.keys()])];
        return [
            { key: "all", label: this.el.dataset.allLabel || _t("All"), count: this.itemEls.length },
            ...labels.map((label) => ({
                key: label.toLowerCase(),
                label,
                count: counts.get(label),
            })),
        ];
    }

    /**
     * @param {HTMLElement} itemEl
     * @returns {string}
     */
    getCategory(itemEl) {
        return (itemEl.dataset.category || "").trim();
    }

    /**
     * @param {HTMLElement} itemEl
     * @returns {boolean}
     */
    isShown(itemEl) {
        return (
            this.activeFilter === "all" ||
            this.getCategory(itemEl).toLowerCase() === this.activeFilter
        );
    }

    /**
     * @returns {string}
     */
    getCountLabel() {
        const total = this.itemEls.length;
        const shown = this.itemEls.filter((itemEl) => this.isShown(itemEl)).length;
        return shown === total
            ? _t("Showing all %s projects", total)
            : _t("Showing %(shown)s of %(total)s projects", { shown, total });
    }

    /**
     * @param {MouseEvent} ev
     */
    onFilterClick(ev) {
        this.activeFilter = ev.currentTarget.dataset.filter;
    }
}

registry.category("public.interactions").add("theme_aivy.work_filter", AivyWorkFilter);
