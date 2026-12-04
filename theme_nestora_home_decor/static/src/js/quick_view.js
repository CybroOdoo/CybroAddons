/**
 * Nestora quick view.
 *
 * The "Quick view" button of a product tile opens the product in a modal. Its
 * content goes through `insert` so the standard add to cart interaction runs on
 * it, which keeps the product configurator and the cart notification.
 */
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

export class NestoraQuickView extends Interaction {
    static selector = "#o_nestora_quick_view";
    dynamicContent = {
        _document: {
            "t-on-click": this.locked(this.onDocumentClick, true),
        },
        _root: {
            "t-on-hidden.bs.modal": this.clearContent,
        },
    };

    setup() {
        this.contentEl = this.el.querySelector(".o_nestora_quick_content");
    }

    /**
     * Open the product of the clicked "Quick view" button.
     *
     * @param {MouseEvent} ev
     */
    async onDocumentClick(ev) {
        const buttonEl = ev.target.closest(".o_nestora_quick_btn");
        if (!buttonEl) {
            return;
        }
        ev.preventDefault();
        const html = await this.waitFor(
            rpc("/theme_nestora_home_decor/quick_view", {
                product_template_id: parseInt(buttonEl.dataset.productTemplateId),
            })
        );
        if (!html) {
            return;
        }
        this.clearContent();
        const parsedDocument = new DOMParser().parseFromString(html, "text/html");
        this.insert(parsedDocument.body.firstElementChild, this.contentEl);
        window.Modal.getOrCreateInstance(this.el).show();
    }

    /**
     * Drop the content of the previous product.
     */
    clearContent() {
        this.contentEl.replaceChildren();
    }
}

registry.category("public.interactions").add("theme_nestora_home_decor.quick_view", NestoraQuickView);
