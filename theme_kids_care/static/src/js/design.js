import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class KidsCareDesign extends Interaction {
    static selector = "body";
    dynamicContent = {
        ".kids-design-submit-on-change": { "t-on-change": this.submitFilters },
        ".kids-design-gallery-thumb": { "t-on-click.prevent": this.selectImage },
        ".kids-design-order-comment": { "t-on-change": this.locked(this.saveComment, true) },
        _root: { "t-on-product_changed": this.changeProductImage },
    };
    submitFilters(ev) {
        ev.currentTarget.form.requestSubmit();
    }
    selectImage(ev) {
        const image = document.querySelector("[data-kids-main-image]");
        if (image) image.src = ev.currentTarget.querySelector("img").src;
    }
    changeProductImage(ev) {
        const image = document.querySelector("[data-kids-main-image]");
        if (image && ev.detail.productId) {
            image.src = `/web/image/product.product/${ev.detail.productId}/image_1024`;
        }
    }
    async saveComment(ev) {
        await this.waitFor(rpc("/theme_kids_care/order-comment", {
            comment: ev.currentTarget.value,
        }));
    }
}
registry.category("public.interactions").add("theme_kids_care.design", KidsCareDesign);


// Sort By / Show selectors: each option's value is the URL to load.
// Delegated on the document (independent of the interaction lifecycle).
if (!window.__kidsCareSortSelect) {
    window.__kidsCareSortSelect = true;
    document.addEventListener("change", (ev) => {
        const select = ev.target.closest?.(".kids-sort-select");
        if (select && select.value) {
            window.location.assign(select.value);
        }
    });
}

// Suggested accessories (cart page): once added, drop the row at once and reload so the cart table
// shows the new line. The server no longer suggests products already in the cart, so a failed add
// simply brings the row back on reload.
if (!window.__kidsCareAccessoryAdd) {
    window.__kidsCareAccessoryAdd = true;
    document.addEventListener("click", (ev) => {
        const button = ev.target.closest?.("#suggested_products button[name='add_to_cart']");
        if (!button) {
            return;
        }
        const row = button.closest("#suggested_products > div");
        setTimeout(() => {
            row?.remove();
            window.location.reload();
        }, 1200);
    });
}
