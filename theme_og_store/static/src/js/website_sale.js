/** @odoo-module */

import publicWidget from "@web/legacy/js/public/public_widget";
import { jsonrpc } from "@web/core/network/rpc_service";
import wSaleUtils from '@website_sale/js/website_sale_utils';


publicWidget.registry.Bestseller = publicWidget.Widget.extend({
    selector : '.o_wsale_products_main_row',

    events: {
        'click #load-more-btn': 'onClickLoadMore',
        'click #show-less-btn': 'onClickShowLess',
        'click .o_add_wishlist': '_onAddToWishlist',
        'click .cart-btn': '_onAddToCart',
    },

    start() {
        this._super(...arguments);
        this.currentProductCount = 12;
        this._initializeCarousel();
        this._recommendedCarousel();
        this._allCarousel();
    },

    _escapeHtml(value) {
        const div = document.createElement('div');
        div.textContent = value ?? '';
        return div.innerHTML;
    },

    _onAddToWishlist(ev) {
        const $btn = $(ev.currentTarget);
        if ($btn.prop('disabled')) {
            return;
        }
        const productName = $btn.closest('.item').find('.product-title').text().trim();
        this.call("notification", "add", `${productName || 'Product'} added to your wishlist.`, {
            type: "success",
        });
    },

    async _onAddToCart(ev) {
        ev.preventDefault();
        ev.stopPropagation();

        const $button = $(ev.currentTarget);
        const productId = parseInt($button.data('product-id'), 10);

        if (!productId) {
            return;
        }

        try {
            const result = await jsonrpc('/shop/cart/update_json', {
                product_id: productId,
                add_qty: 1,
                display: false,
                force_create: true,
            });

            if (result) {
                if (wSaleUtils) {
                    wSaleUtils.updateCartNavBar(result);
                    if (result.notification_info) {
                        wSaleUtils.showCartNotification(this.call.bind(this), result.notification_info);
                    }
                    const $cart = $('header .o_wsale_my_cart').first();
                    if ($cart.length) {
                        wSaleUtils.animateClone($cart, $button, 25, 40);
                    }
                } else {
                    const $quantity = $(".my_cart_quantity");
                    if ($quantity.length) {
                        $quantity.text(result.cart_quantity || 0);
                    }
                    this.call("notification", "add", "Product added to your cart.", {
                        type: "success",
                    });
                    $button.addClass('added-to-cart');
                    setTimeout(() => {
                        $button.removeClass('added-to-cart');
                    }, 1000);
                }
            }
        } catch {
            return;
        }
    },

    onClickLoadMore(ev) {
        const allProductsSection = this.el.querySelector('.all-products-section');

        // Parse all products from the data attribute
        const products = JSON.parse(allProductsSection.getAttribute('data-all-products') || '[]');

        // Since we know the first 12 products are already displayed, let's use 12 as our starting point
        const productsPerPage = 12;

        // Check if there are more products to load
        if (this.currentProductCount >= products.length) {
            // You can also hide the load more button here
            ev.target.style.display = 'none';
            return;
        }

        // Get the next set of products (products 13-24)
        const nextProducts = products.slice(this.currentProductCount, this.currentProductCount + productsPerPage);

        // Function to continue with rendering after attributes are checked
        const continueWithRendering = () => {
            // Create a new section for the next products
            const newSection = document.createElement('section');
            newSection.className = 'best_seller loaded-more-section';

            const newCol = document.createElement('div');
            newCol.className = 'col-lg-12';

            const newCarousel = document.createElement('div');
            newCarousel.className = 'owl-carousel owl-theme';

            nextProducts.forEach((product) => {
                const name = this._escapeHtml(product.name);
                const url = this._escapeHtml(product.url);
                const imageUrl = this._escapeHtml(product.image_url);
                const currencySymbol = this._escapeHtml(product.currency_symbol);
                const price = this._escapeHtml(product.price);
                const productId = parseInt(product.product_id, 10) || 0;
                const variantId = parseInt(product.product_variant_id, 10) || 0;
                const itemId = parseInt(product.id, 10) || 0;
                const productHTML = `
                    <div class="item">
                        <div class="d-flex flex-column h-100">
                            <a href="${url}" class="text-decoration-none text-reset">
                                <div class="img-product">
                                    <img src="${imageUrl}" alt="Product Image"/>
                                </div>
                            </a>
                            <div class="p-3 product-content d-flex flex-column flex-grow-1 justify-content-between">
                                <a href="${url}" class="product-info text-decoration-none text-reset">
                                    <h6 class="product-title text-dark mt-1">${name}</h6>
                                    <h3 class="price-product"><b>${currencySymbol} ${price}</b></h3>
                                </a>
                                <div class="ratingandcart d-flex align-items-center justify-content-between mt-auto pt-2">
                                    <div class="action-buttons d-flex align-items-center gap-1">
                                        ${variantId && product.type !== 'combo' ?
                                          `<button class="btn btn-action-icon o_add_wishlist"
                                            type="button"
                                            data-product-template-id="${productId}"
                                            data-product-product-id="${variantId}"
                                            id="${itemId}"
                                            role="button"
                                            title="Add to Wishlist">
                                            <i class="fa fa-heart"></i>
                                          </button>` : ''}
                                        ${variantId && product.has_attributes ?
                                          `<button class="d-none d-md-inline-flex btn btn-action-icon o_add_compare"
                                            type="button"
                                            role="button"
                                            aria-label="Compare"
                                            title="Compare"
                                            id="${itemId}"
                                            data-product-product-id="${variantId}"
                                            data-action="o_comparelist">
                                            <i class="fa fa-exchange"></i>
                                          </button>` : ''}
                                    </div>
                                    <div class="container-rating ms-auto">
                                        <a href="#" class="cart-btn" data-product-id="${variantId}" data-product-template-id="${productId}" title="Add to Cart">
                                            <img class="cart-icon" src="/theme_og_store/static/src/img/products/cart-icon.svg" alt="Cart Icon"/>
                                        </a>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                `;
                newCarousel.innerHTML += productHTML;
            });

            newCol.appendChild(newCarousel);
            newSection.appendChild(newCol);

            // Insert the new section before the Load More button container
            const mainContainer = this.el.querySelector('.all-products-section') || document.body;
            const loadMoreWrapper = mainContainer.querySelector('#load-more-btn')?.closest('.text-center');
            if (loadMoreWrapper) {
                mainContainer.insertBefore(newSection, loadMoreWrapper);
            } else {
                mainContainer.appendChild(newSection);
            }

            // Initialize owl carousel for the new section if needed
            if (typeof $ !== 'undefined' && $.fn.owlCarousel) {
                $(newCarousel).owlCarousel({
                    loop: false,
                    margin: 20,
                    nav: true,
                    responsiveClass: true,
                    dots: true,
                    responsive: {
                        0: { items: 2, nav: true, margin: 10 },
                        576: { items: 3, nav: true, margin: 15 },
                        768: { items: 4, nav: true, margin: 15 },
                        1000: { items: 5, nav: true, loop: false, margin: 20 },
                        1300: { items: 6, nav: true, loop: false, margin: 20 }
                    }
                });
            }

            // Update the current product count
            this.currentProductCount += nextProducts.length;

            // Show the Show Less button once extra products are loaded
            const showLessBtn = mainContainer.querySelector('#show-less-btn');
            if (showLessBtn) {
                showLessBtn.style.display = '';
            }

            // Hide load more button if no more products
            if (this.currentProductCount >= products.length) {
                ev.currentTarget.style.display = 'none';
            }
        };

        continueWithRendering();
    },

    onClickShowLess(ev) {
        const mainContainer = this.el.querySelector('.all-products-section');
        if (!mainContainer) return;

        mainContainer.querySelectorAll('.loaded-more-section').forEach(section => {
            section.remove();
        });

        this.currentProductCount = 12;

        const showLessBtn = mainContainer.querySelector('#show-less-btn');
        if (showLessBtn) {
            showLessBtn.style.display = 'none';
        }

        const loadMoreBtn = mainContainer.querySelector('#load-more-btn');
        if (loadMoreBtn) {
            loadMoreBtn.style.display = '';
        }

        mainContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
    },

    _initializeCarousel() {
        const $slider = this.$('#carousel-1');
        if (!$slider.length) return;

        // Initialize Owl Carousel
        $slider.owlCarousel({
                  loop: false,
                  margin: 20,
                  responsiveClass: true,
                  dots: true,
                  responsive: {
                    0: { items: 2, nav: true, margin: 10 },
                    576: { items: 3, nav: true, margin: 15 },
                    768: { items: 4, nav: true, margin: 15 },
                    1000: { items: 5, nav: true, loop: false, margin: 20 },
                    1300: { items: 6, nav: true, loop: false, margin: 20 }
                  }
        });
    },

    _recommendedCarousel() {
        const $slider = this.$('#carousel-2');
        if (!$slider.length) return;

        // Initialize Owl Carousel
        $slider.owlCarousel({
                  loop: false,
                  margin: 20,
                  responsiveClass: true,
                  dots: true,
                  responsive: {
                    0: { items: 2, nav: true, margin: 10 },
                    576: { items: 3, nav: true, margin: 15 },
                    768: { items: 4, nav: true, margin: 15 },
                    1000: { items: 5, nav: true, loop: false, margin: 20 },
                    1300: { items: 6, nav: true, loop: false, margin: 20 }
                  }
        });
    },

    _allCarousel() {
        const $slider = this.$('#carousel-3');
        if (!$slider.length) return;

        // Initialize Owl Carousel
        $slider.owlCarousel({
                  loop: false,
                  margin: 20,
                  responsiveClass: true,
                  dots: true,
                  responsive: {
                    0: { items: 2, nav: true, margin: 10 },
                    576: { items: 3, nav: true, margin: 15 },
                    768: { items: 4, nav: true, margin: 15 },
                    1000: { items: 5, nav: true, loop: false, margin: 20 },
                    1300: { items: 6, nav: true, loop: false, margin: 20 }
                  }
        });
    },

});
