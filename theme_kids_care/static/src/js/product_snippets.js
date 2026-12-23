import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class KidsCareProductSnippets extends Interaction {
    static selector = ".o_wsale_products_page, .section-tab, .section-all-the-snekers, .section-best-sellers, .section-skincare-products, .section-skin-care-product";
    dynamicContent = {
        ".badge-attr-select, .color-attr-select": { "t-on-click": this.selectAttribute },
        ".size-1, .size-2": { "t-on-click": this.selectSize },
    };
    selectAttribute(ev) {
        const target = ev.currentTarget;
        const selector = target.matches(".color-attr-select") ? ".color-attr-select" : ".badge-attr-select";
        for (const sibling of target.parentElement.querySelectorAll(selector)) {
            sibling.classList.remove("active", "bg-primary", "text-white");
        }
        target.classList.add("active");
    }
    selectSize(ev) {
        for (const sibling of ev.currentTarget.parentElement.children) {
            sibling.classList.remove("active1");
        }
        ev.currentTarget.classList.add("active1");
    }
}
registry.category("public.interactions").add("theme_kids_care.product_snippets", KidsCareProductSnippets);
