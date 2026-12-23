import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/**
 * Shop cards: choosing Size/Color switches the variant that "Add to Cart"
 * (and the wishlist heart) will use, plus the image and price.
 */
export class KidsCardVariants extends Interaction {
    static selector = ".product-card-custom, .kids-card-classic";
    dynamicContent = {
        ".kids-attr-option": { "t-on-click": this.selectOption },
    };

    selectOption(ev) {
        const option = ev.currentTarget;
        const line = option.closest(".kids-attr-line");
        line.querySelectorAll(".kids-attr-option").forEach((el) => el.classList.remove("active", "active1"));
        // The classic card marks sizes with "active1"; the 19-style card uses "active".
        option.classList.add(option.classList.contains("kids-card-size") ? "active1" : "active");
        this.updateVariant();
    }

    updateVariant() {
        const data = this.el.querySelector(".kids-variant-data");
        if (!data) {
            return;
        }
        const variants = JSON.parse(data.dataset.variants || "[]");
        const selected = [...this.el.querySelectorAll(".kids-attr-option.active, .kids-attr-option.active1")]
            .map((el) => parseInt(el.dataset.ptavId))
            .sort((a, b) => a - b);
        const variant = variants.find((v) => {
            const ids = [...v.ptavs].sort((a, b) => a - b);
            return ids.length === selected.length && ids.every((id, i) => id === selected[i]);
        });
        const button = this.el.querySelector("button[name='add_to_cart']");
        if (button) {
            button.disabled = !variant;
            if (variant) {
                button.dataset.productId = variant.id;
                button.dataset.ptavIds = JSON.stringify(variant.ptavs);
            }
        }
        if (!variant) {
            return;
        }
        const heart = this.el.querySelector(".o_add_wishlist_toggle");
        if (heart) {
            heart.dataset.productProductId = variant.id;
        }
        const image = this.el.querySelector(".product-image-container img");
        if (image) {
            image.src = `/web/image/product.product/${variant.id}/image_512`;
        }
        const price = this.el.querySelector(`.kids-variant-price[data-variant-id="${variant.id}"]`);
        const priceEl = this.el.querySelector(".price-section h2");
        if (price && priceEl) {
            priceEl.textContent = price.textContent.trim();
        }
    }
}

registry.category("public.interactions").add("theme_kids_care.card_variants", KidsCardVariants);
