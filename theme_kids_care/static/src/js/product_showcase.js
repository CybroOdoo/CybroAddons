import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ProductInfoShowcase extends Interaction {
    static selector = ".section-tab";
    dynamicContent = {
        ".nav-link": { "t-on-click": this.selectTab },
        ".color-attr-select, .badge-attr-select": { "t-on-click": this.selectAttribute },
    };
    selectAttribute(ev) {
        const target = ev.currentTarget;
        const isColor = target.classList.contains("color-attr-select");
        for (const sibling of target.parentElement.children) {
            if (sibling === target) continue;
            sibling.classList.remove("active");
            if (!isColor) {
                sibling.classList.remove("bg-dark", "text-white");
                sibling.classList.add("text-dark");
            }
        }
        target.classList.add("active");
        if (!isColor) {
            target.classList.add("bg-dark", "text-white");
            target.classList.remove("text-dark");
        }
    }
    selectTab(ev) {
        const target = ev.currentTarget;
        const tabId = target.getAttribute("data-bs-target");
        if (!tabId) return;
        for (const link of target.closest(".nav-tabs").querySelectorAll(".nav-link")) {
            link.classList.toggle("active", link === target);
            link.setAttribute("aria-selected", String(link === target));
        }
        for (const pane of this.el.querySelectorAll(".tab-content-babycare .tab-pane")) {
            pane.classList.toggle("show", `#${pane.id}` === tabId);
            pane.classList.toggle("active", `#${pane.id}` === tabId);
        }
    }
}
registry.category("public.interactions").add("theme_kids_care.product_showcase", ProductInfoShowcase);
