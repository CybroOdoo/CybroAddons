/** @odoo-module */

import { renderToElement } from "@web/core/utils/render";
import publicWidget from "@web/legacy/js/public/public_widget";
import { jsonrpc } from "@web/core/network/rpc_service";

publicWidget.registry.get_product_tab = publicWidget.Widget.extend({
    selector : '.categories_section',
    async willStart() {
        const result = await jsonrpc('/get_product_categories', {});
        if(result){
            this.$target.empty().html(renderToElement('theme_og_store.category_data', {result: result}))
        }
    },

    start() {
        this._super(...arguments);
        this._initializeCarousel();
    },

    _initializeCarousel() {
        const $slider = this.$('#slider');
        if (!$slider.length) return;

        // Initialize Owl Carousel
        $slider.owlCarousel({
            loop: true,
            margin: 24,
            nav: false,
            dots: false,
            responsive: {
                0: { items: 2, margin: 12 },
                420: { items: 3, margin: 14 },
                576: { items: 4, margin: 16 },
                768: { items: 5, margin: 20 },
                1000: { items: 6, margin: 24 },
                1200: { items: 7, margin: 24 }
            }
        });
    },

});