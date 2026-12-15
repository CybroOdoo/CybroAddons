import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

export class VeloxTheme extends Interaction {
    static selector = '#wrapwrap';

    dynamicContent = {
        '#openSearchBtn': { 't-on-click': this._onOpenSearch },
        '#closeSearchBtn': { 't-on-click': this._onCloseSearch },
        '.velox-search-overlay': { 't-on-click': this._onOverlayClick },
        '[data-velox-cart="1"]': { 't-on-click': this.locked(this._onCartClick, true) },
        _window: {
            't-on-keydown': this._onKeydown,
            't-on-scroll': this._onScroll,
        },
    };

    start() {
        this._navSticky();
        this._parallax();
        this._syncWishlistUI();
    }

    get editableMode() {
        return document.body.classList.contains('editor_enable');
    }

    // ── SEARCH OVERLAY ──

    _onOpenSearch(e) {
        if (this.editableMode) {
            return;
        }
        e.preventDefault();
        const overlay = this.el.querySelector('#searchOverlay');
        const input = this.el.querySelector('#searchInput');
        if (overlay) {
            overlay.classList.add('active');
            document.body.style.overflow = 'hidden';
            if (input) {
                this.waitForTimeout(() => input.focus(), 200);
            }
        }
    }

    _onCloseSearch() {
        if (this.editableMode) {
            return;
        }
        const overlay = this.el.querySelector('#searchOverlay');
        if (overlay) {
            overlay.classList.remove('active');
            document.body.style.overflow = '';
        }
    }

    _onOverlayClick(e) {
        if (this.editableMode) {
            return;
        }
        const overlay = this.el.querySelector('#searchOverlay');
        if (e.target === overlay) {
            this._onCloseSearch();
        }
    }

    _onKeydown(e) {
        if (this.editableMode) {
            return;
        }
        if (e.key === 'Escape') {
            this._onCloseSearch();
        }
    }

    _onScroll() {
        const nav = this.el.querySelector('.velox-nav');
        if (nav) {
            nav.classList.toggle('velox-nav-scrolled', window.scrollY > 40);
        }
        const hero = this.el.querySelector('.s_velox_hero');
        if (
            hero &&
            window.innerWidth >= 992 &&
            !window.matchMedia('(prefers-reduced-motion: reduce)').matches &&
            !window.matchMedia('(hover: none) and (pointer: coarse)').matches
        ) {
            hero.style.backgroundPositionY = `calc(50% + ${window.scrollY * 0.25}px)`;
        }
    }

    // ── CART & WISHLIST HELPERS ──

    _showFeedback(btn, ok) {
        if (!btn) {
            return;
        }
        const icon = btn.querySelector('i');
        const saved = {
            cls: icon ? icon.className : '',
            dataIcon: icon ? icon.dataset.icon : '',
            bg: btn.style.background,
            color: btn.style.color,
        };
        if (icon) {
            icon.dataset.icon = ok ? 'check' : 'close';
            icon.classList.remove('oi-filled');
        }
        btn.style.background = ok ? '#22c55e' : '#ef4444';
        btn.style.color = '#fff';
        this.waitForTimeout(() => {
            if (icon) {
                icon.className = saved.cls;
                icon.dataset.icon = saved.dataIcon;
            }
            btn.style.background = saved.bg;
            btn.style.color = saved.color;
        }, 1400);
    }

    async _onCartClick(event) {
        if (this.editableMode) {
            return;
        }
        event.preventDefault();
        event.stopPropagation();

        const button = event.currentTarget;
        const { productTemplateId, productProductId, productType } = button.dataset;
        try {
            const quantity = await this.waitFor(this.services.cart.add({
                productTemplateId: Number(productTemplateId),
                productId: Number(productProductId) || undefined,
                isCombo: productType === 'combo',
            }, { showQuantity: false }));
            if (quantity > 0) {
                this._showFeedback(button, true);
            }
        } catch {
            this._showFeedback(button, false);
        }
    }

    destroy() {
        const overlay = this.el.querySelector('#searchOverlay');
        if (overlay?.classList.contains('active')) {
            document.body.style.overflow = '';
        }
    }

    // ── INTERACTION HELPERS ──

    _navSticky() {
        const nav = this.el.querySelector('.velox-nav');
        if (!nav) {
            return;
        }
        this._onScroll();
    }

    _parallax() {
        const hero = this.el.querySelector('.s_velox_hero');
        if (hero) {
            this._onScroll();
        }
    }

    _syncWishlistUI() {
        let ids = [];
        try {
            ids = JSON.parse(sessionStorage.getItem('wishlist_product_ids') || '[]');
        } catch {
            // Ignore malformed wishlist data in session storage.
        }
        if (ids.length) {
            this.el.querySelectorAll('.o_add_wishlist, .o_add_wishlist_dyn, .velox-grid-wishlist-btn').forEach((btn) => {
                const pid = parseInt(btn.dataset.productProductId);
                if (pid && ids.includes(pid)) {
                    btn.disabled = true;
                    btn.classList.add('disabled', 'o_in_wishlist');
                    const icon = btn.querySelector('.oi, .fa');
                    if (icon) {
                        icon.classList.add('oi-filled');
                    }
                }
            });
        }
    }
}

registry.category('public.interactions').add('theme_velox.theme', VeloxTheme);
