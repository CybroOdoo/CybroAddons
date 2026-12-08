import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { PaymentForm } from "@payment/interactions/payment_form";

export class WebsiteSaleOffcanvasCustom extends Interaction {
    static selector = "#o_wsale_offcanvas";
    dynamicContent = {
        _root: {
            "t-on-show.bs.offcanvas": this.toggleFilters,
            "t-on-hidden.bs.offcanvas": this.toggleFilters,
            "t-on-shown.bs.offcanvas": this.onOffcanvasShown,
            "t-on-hide.bs.offcanvas": this.onOffcanvasHide,
        },
        'input[type="range"]': {
            "t-on-input": (ev) => this._updateSliderBackground(ev.currentTarget),
        },
    };

    start() {
        this._setupAnimations();
    }

    destroy() {
        this._removeStaggerAnimation();
        this._removeBackdropEffect();
    }

    _setupAnimations() {
        this.el.style.scrollBehavior = "smooth";
        this._setupFilterTypes();
        this._initializePriceSliders();
    }

    _setupFilterTypes() {
        for (const item of this.el.querySelectorAll(".custom-accordion-item")) {
            const button = item.querySelector(".custom-accordion-button b");
            if (!button) {
                continue;
            }
            const filterText = button.textContent.toLowerCase().trim();
            if (filterText.includes("categor")) {
                item.setAttribute("data-filter-type", "category");
            } else if (filterText.includes("price")) {
                item.setAttribute("data-filter-type", "price");
            } else if (filterText.includes("tag")) {
                item.setAttribute("data-filter-type", "tags");
            } else {
                item.setAttribute("data-filter-type", "attribute");
            }
        }
    }

    _initializePriceSliders() {
        for (const slider of this.el.querySelectorAll('input[type="range"]')) {
            this._updateSliderBackground(slider);
        }
    }

    _updateSliderBackground(slider) {
        const min = slider.min || 0;
        const max = slider.max || 100;
        const percentage = ((slider.value - min) / (max - min)) * 100;
        slider.style.setProperty("--value", `${percentage}%`);
    }

    _addStaggerAnimation() {
        const items = this.el.querySelectorAll(".custom-accordion-item");
        items.forEach((item, index) => {
            item.style.animationDelay = `${index * 0.1}s`;
            item.classList.add("animate-in");
        });
    }

    _removeStaggerAnimation() {
        for (const item of this.el.querySelectorAll(".custom-accordion-item")) {
            item.classList.remove("animate-in");
            item.style.animationDelay = "";
        }
    }

    toggleFilters() {
        for (const btn of this.el.querySelectorAll("button[data-status]")) {
            const shouldExpand =
                btn.classList.contains("collapsed") && btn.dataset.status === "active";
            const shouldCollapse =
                !btn.classList.contains("collapsed") && btn.dataset.status === "inactive";
            if (shouldExpand || shouldCollapse) {
                btn.click();
            }
        }
    }

    onOffcanvasShown() {
        this._addStaggerAnimation();
        const firstFocusable = this.el.querySelector("button, input, select, textarea, a[href]");
        firstFocusable?.focus();
        this._initializePriceSliders();
        this._addBackdropEffect();
    }

    onOffcanvasHide() {
        this._removeStaggerAnimation();
        this._removeBackdropEffect();
    }

    _addBackdropEffect() {
        const backdrop = document.querySelector(".offcanvas-backdrop");
        if (backdrop) {
            backdrop.style.backdropFilter = "blur(5px)";
            backdrop.style.backgroundColor = "rgba(0, 0, 0, 0.3)";
        }
    }

    _removeBackdropEffect() {
        const backdrop = document.querySelector(".offcanvas-backdrop");
        if (backdrop) {
            backdrop.style.backdropFilter = "";
            backdrop.style.backgroundColor = "";
        }
    }
}

export class CustomFilterInteractions extends Interaction {
    static selector = ".custom-list-item";
    dynamicContent = {
        _root: {
            "t-on-mouseenter": this.onMouseEnter,
            "t-on-mouseleave": this.onMouseLeave,
        },
        'input[type="checkbox"], input[type="radio"]': {
            "t-on-click": this.onFilterChange,
        },
        "input.o_electronest_nav_radio[data-href]": {
            "t-on-click": this.onNavRadioClick,
        },
    };

    onNavRadioClick(ev) {
        const href = ev.currentTarget.dataset.href;
        if (href) {
            window.location.href = href;
        }
    }

    setup() {
        this.pulseTimer = null;
    }

    destroy() {
        if (this.pulseTimer) {
            clearTimeout(this.pulseTimer);
            this.pulseTimer = null;
        }
    }

    onMouseEnter(ev) {
        const item = ev.currentTarget;
        item.style.transform = "translateX(4px)";
        item.style.transition = "all 0.2s ease";
    }

    onMouseLeave(ev) {
        ev.currentTarget.style.transform = "";
    }

    onFilterChange(ev) {
        const input = ev.currentTarget;
        const item = input.closest(".custom-list-item");
        if (!item) {
            return;
        }
        if (input.checked) {
            item.style.backgroundColor = "rgba(0, 123, 255, 0.08)";
            item.style.borderRadius = "8px";
            item.style.margin = "0 -0.5rem";
            item.style.padding = "0.5rem 0.5rem";
            item.style.animation = "pulse 0.3s ease-out";
            clearTimeout(this.pulseTimer);
            this.pulseTimer = setTimeout(() => {
                item.style.animation = "";
            }, 300);
        } else {
            item.style.backgroundColor = "";
            item.style.borderRadius = "";
            item.style.margin = "";
            item.style.padding = "0.5rem 0";
        }
    }
}

export class WebsiteSaleLayout extends Interaction {
    static selector = ".oe_website_sale";
    static selectorHas = ".o_wsale_apply_layout";
    dynamicContent = {
        ".o_wsale_apply_layout input": {
            "t-on-click": this.onApplyShopLayoutChange,
        },
    };

    setup() {
        this.currentLayoutMode = "grid";
    }

    async willStart() {
        this.currentLayoutMode = await this.waitFor(
            this.services.orm.call("website", "get_shop_product_layout", [])
        );
    }

    start() {
        this._updateLayoutActiveClasses(this.currentLayoutMode);
    }

    _updateLayoutActiveClasses(layoutMode) {
        const gridLabel = this.el.querySelector('label[for="o_wsale_apply_grid"]');
        const listLabel = this.el.querySelector('label[for="o_wsale_apply_list"]');
        const activeClass =
            this.el.querySelector(".o_wsale_apply_layout")?.dataset.activeClasses || "active";
        if (!gridLabel || !listLabel) {
            return;
        }
        gridLabel.classList.toggle(activeClass, layoutMode !== "list");
        listLabel.classList.toggle(activeClass, layoutMode === "list");
    }

    async onApplyShopLayoutChange(ev) {
        const clickedValue = ev.currentTarget.value;
        this._updateLayoutActiveClasses(clickedValue);
        await this.waitFor(
            this.services.orm.call("website", "set_shop_product_layout", [clickedValue])
        );
        window.location.reload();
    }
}

export class ElectronestProductQuantity extends Interaction {
    static selector = ".o_electronest_qty_count";
    dynamicContent = {
        ".o_electronest_qty_dec": {
            "t-on-click": () => this.adjustQuantity(-1),
        },
        ".o_electronest_qty_inc": {
            "t-on-click": () => this.adjustQuantity(1),
        },
    };

    adjustQuantity(delta) {
        const input = this.el.querySelector('input[name="add_qty"]');
        if (!input) {
            return;
        }
        const current = parseInt(input.value || "1", 10) || 1;
        input.value = Math.max(1, current + delta);
        input.dispatchEvent(new Event("change", { bubbles: true }));
    }
}

registry
    .category("public.interactions")
    .add("theme_electronest.website_sale_offcanvas_custom", WebsiteSaleOffcanvasCustom);
registry
    .category("public.interactions")
    .add("theme_electronest.custom_filter_interactions", CustomFilterInteractions);
registry
    .category("public.interactions")
    .add("theme_electronest.website_sale_layout", WebsiteSaleLayout);
registry
    .category("public.interactions")
    .add("theme_electronest.product_quantity", ElectronestProductQuantity);

patch(PaymentForm.prototype, {
    /**
     * Keep same-origin payment redirects inside Odoo's Website Preview iframe
     * so mobile preview stays active through payment status and confirmation.
     *
     * @override
     */
    _processRedirectFlow(providerCode, paymentOptionId, paymentMethodCode, processingValues) {
        if (window.self !== window.top) {
            const div = document.createElement("div");
            div.innerHTML = processingValues["redirect_form_html"];
            const redirectForm = div.querySelector("form");
            if (redirectForm) {
                const actionUrl = new URL(
                    redirectForm.getAttribute("action") || window.location.href,
                    window.location.origin
                );
                if (actionUrl.origin === window.location.origin) {
                    redirectForm.setAttribute("id", "o_payment_redirect_form");
                    redirectForm.setAttribute("target", "_self");
                    document.body.appendChild(redirectForm);
                    redirectForm.submit();
                    return;
                }
            }
        }
        return super._processRedirectFlow(...arguments);
    },
});
