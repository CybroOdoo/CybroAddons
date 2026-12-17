/** @odoo-module **/

import { patch } from '@web/core/utils/patch';
import { ProductPage } from '@website_sale/interactions/product_page';

function hideAddToCartForCallForPrice(parent) {
    const addToCartWrap = parent.querySelector('#add_to_cart_wrap');
    const contactUsButton = parent.closest('#product_details')
        ?.querySelector('#contact_us_wrapper');
    const quantity = parent.querySelector('.css_quantity');
    const outOfStockWrapper = parent.querySelector('#out_of_stock_buttons_wrapper');
    const callForPriceWrap = parent.querySelector('#call_for_price_wrap');

    addToCartWrap?.classList.remove('d-inline-flex');
    addToCartWrap?.classList.add('d-none');
    quantity?.classList.remove('d-inline-flex');
    quantity?.classList.add('d-none');
    contactUsButton?.classList.remove('d-flex');
    contactUsButton?.classList.add('d-none');
    outOfStockWrapper?.classList.remove('d-flex');
    outOfStockWrapper?.classList.add('d-none');
    callForPriceWrap?.classList.remove('d-none');
    callForPriceWrap?.classList.add('d-flex');
}

patch(ProductPage.prototype, {
    /**
     * Keep Add to Cart, quantity, and Contact Us hidden when Call for Price is enabled.
     *
     * @override
     */
    async _onChangeCombination(ev, parent, combination, attributeValueImages) {
        await super._onChangeCombination(...arguments);
        if (combination.price_call) {
            hideAddToCartForCallForPrice(parent);
        }
    },

    /**
     * Keep Add to Cart and Out of Stock buttons hidden when Call for Price is enabled.
     *
     * @override
     */
    _toggleOutOfStockButtons(parent, combination, in_stock) {
        super._toggleOutOfStockButtons(...arguments);
        if (combination.price_call) {
            hideAddToCartForCallForPrice(parent);
        }
    },
});

// Ensure Call for Price modals are direct children of <body> so ancestor containers
// (e.g. on wishlist/comparison pages) never clip or trap the Bootstrap modal.
document.addEventListener('show.bs.modal', (ev) => {
    const modal = ev.target;
    if (modal?.id?.startsWith('cfp_pop_up_') && modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
});
