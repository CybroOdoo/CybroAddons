/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

export class LiveloShopFilter extends Interaction {
    static selector = '.section-properties-listing';

    setup() {
        this.filterForm = this.el.querySelector('.property-list-rent-sale form');
        this.sortForm = this.el.querySelector('.properties-listing-sort form');
        this._debounceTimer = null;
        this._abortController = null;

        this.registerCleanup(() => {
            if (this._debounceTimer) {
                clearTimeout(this._debounceTimer);
            }
            if (this._abortController) {
                this._abortController.abort();
            }
        });
    }

    start() {
        if (this.filterForm) {
            const onFilterSubmit = (e) => {
                e.preventDefault();
                this._applyFilters();
            };
            const onFilterInput = (e) => {
                if (e.target.matches('input[name="search"], input[name="location"]')) {
                    clearTimeout(this._debounceTimer);
                    this._debounceTimer = setTimeout(() => this._applyFilters(), 300);
                }
            };
            const onFilterChange = (e) => {
                if (e.target.matches('select, input[type="checkbox"]')) {
                    clearTimeout(this._debounceTimer);
                    this._applyFilters();
                }
            };

            this.filterForm.addEventListener('submit', onFilterSubmit);
            this.filterForm.addEventListener('input', onFilterInput);
            this.filterForm.addEventListener('change', onFilterChange);
            this.registerCleanup(() => {
                this.filterForm.removeEventListener('submit', onFilterSubmit);
                this.filterForm.removeEventListener('input', onFilterInput);
                this.filterForm.removeEventListener('change', onFilterChange);
            });
        }

        if (this.sortForm) {
            const onSortSubmit = (e) => {
                e.preventDefault();
                this._applyFilters();
            };
            const onSortChange = (e) => {
                if (e.target.matches('select')) {
                    this._syncSortToFilterForm();
                    this._applyFilters();
                }
            };
            this.sortForm.addEventListener('submit', onSortSubmit);
            this.sortForm.addEventListener('change', onSortChange);
            this.registerCleanup(() => {
                this.sortForm.removeEventListener('submit', onSortSubmit);
                this.sortForm.removeEventListener('change', onSortChange);
            });
        }

        const listingButtons = this.el.querySelectorAll('.rent-button, .sale-button');
        listingButtons.forEach((btn) => {
            const onListingClick = (e) => {
                e.preventDefault();
                if (!this.filterForm) {
                    return;
                }
                const listingInput = this.filterForm.querySelector('input[name="listing"]');
                if (!listingInput) {
                    return;
                }
                const targetListing = btn.classList.contains('rent-button') ? 'rent' : 'sale';
                const nextListing = listingInput.value === targetListing ? '' : targetListing;
                listingInput.value = nextListing;

                listingButtons.forEach((b) => b.classList.remove('active-tab'));
                if (nextListing === 'rent') {
                    this.el.querySelector('.rent-button')?.classList.add('active-tab');
                } else if (nextListing === 'sale') {
                    this.el.querySelector('.sale-button')?.classList.add('active-tab');
                }

                this._applyFilters();
            };
            btn.addEventListener('click', onListingClick);
            this.registerCleanup(() => btn.removeEventListener('click', onListingClick));
        });
    }

    _syncSortToFilterForm() {
        if (!this.filterForm || !this.sortForm) {
            return;
        }
        for (const fieldName of ['per_page', 'sort']) {
            const sortSelect = this.sortForm.querySelector(`select[name="${fieldName}"]`);
            const filterHidden = this.filterForm.querySelector(`input[name="${fieldName}"]`);
            if (sortSelect && filterHidden) {
                filterHidden.value = sortSelect.value;
            }
        }
    }

    _buildUrl() {
        const params = new URLSearchParams();
        if (this.filterForm) {
            this._syncSortToFilterForm();
            const formData = new FormData(this.filterForm);
            for (const [key, value] of formData.entries()) {
                const trimmed = String(value).trim();
                if (trimmed !== '') {
                    params.append(key, trimmed);
                }
            }
        }
        const qs = params.toString();
        return qs ? `/shop?${qs}` : '/shop';
    }

    async _applyFilters() {
        const url = this._buildUrl();
        if (this._abortController) {
            this._abortController.abort();
        }
        this._abortController = new AbortController();
        const { signal } = this._abortController;

        const gridEl = this.el.querySelector('.properti-list');
        if (gridEl) {
            gridEl.style.opacity = '0.5';
            gridEl.style.transition = 'opacity 0.15s ease';
        }

        try {
            const response = await fetch(url, {
                signal,
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });
            if (!response.ok) {
                window.location.href = url;
                return;
            }
            const html = await response.text();
            const doc = new DOMParser().parseFromString(html, 'text/html');

            const newGrid = doc.querySelector('.properti-list');
            if (gridEl && newGrid) {
                gridEl.innerHTML = newGrid.innerHTML;
            }

            const countEl = this.el.querySelector('.span-property-listing-heading');
            const newCount = doc.querySelector('.span-property-listing-heading');
            if (countEl && newCount) {
                countEl.innerHTML = newCount.innerHTML;
            }

            const pagerEl = this.el.querySelector('.pagenation-property');
            const newPager = doc.querySelector('.pagenation-property');
            if (pagerEl && newPager) {
                pagerEl.innerHTML = newPager.innerHTML;
            }

            window.history.replaceState({}, '', url);
        } catch {
            // Ignore aborted or failed filter fetches; grid opacity resets in finally
        } finally {
            if (gridEl) {
                gridEl.style.opacity = '1';
            }
        }
    }
}

registry.category('public.interactions').add('theme_livelo.shop_filter', LiveloShopFilter);
