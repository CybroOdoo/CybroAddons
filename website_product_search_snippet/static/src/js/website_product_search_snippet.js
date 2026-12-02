import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { renderToElement } from "@web/core/utils/render";

export class DynamicSearchSnippet extends Interaction {
    static selector = ".dynamic_search_snippet";
    dynamicContent = {
        ".search_container": { "t-on-click": this._onClick },
        ".search_bar": { "t-on-keyup": this._onKeyUp },
        ".category_options": { "t-on-change": this._filterProducts },
    };

    setup() {
        this._searchTimeout = null;
    }

    /**
     * _onClick: Clears the search input field if clicked outside input/results.
     * @param {Event} ev
     */
    _onClick(ev) {
        if (ev.target.closest('#searchInput') ||
            ev.target.closest('.qweb_product_id') ||
            ev.target.closest('.category_options')) {
            return;
        }
        const searchInput = this.el.querySelector('#searchInput');
        if (searchInput) {
            searchInput.value = "";
        }
        this._clearResults();
    }

    /**
     * Clear the rendered search results.
     */
    _clearResults() {
        const resultsEl = this.el.querySelector('.qweb_product_id');
        if (resultsEl) {
            resultsEl.innerHTML = "";
        }
    }

    /**
     * _onKeyUp: Asynchronously searches and filters products based on user input.
     * @param {Event} ev
     */
    _onKeyUp(ev) {
        clearTimeout(this._searchTimeout);
        const qry = ev.target.value.trim();
        if (!qry) {
            this._clearResults();
            return;
        }

        this._searchTimeout = setTimeout(async () => {
            const categoryOpt = this.el.querySelector(".category_options");
            const category = categoryOpt ? categoryOpt.options[categoryOpt.selectedIndex]?.text : "";

            if (category === "Products") {
                const result = await rpc('/website_product_search/search_products', {
                    qry: qry,
                });
                this._clearResults();
                const resultsEl = this.el.querySelector('.qweb_product_id');
                if (resultsEl) {
                    resultsEl.appendChild(renderToElement('website_product_search_snippet.product_template', {
                        result: result
                    }));
                }
            } else if (category === "Category") {
                const result = await rpc('/website_product_search/product_category', {
                    qry: qry,
                });
                this._clearResults();
                const resultsEl = this.el.querySelector('.qweb_product_id');
                if (resultsEl) {
                    resultsEl.appendChild(renderToElement('website_product_search_snippet.product_category', {
                        result: result
                    }));
                }
            }
        }, 200);
    }

    /**
     * Reset search state when dropdown changes.
     */
    _filterProducts() {
        clearTimeout(this._searchTimeout);
        const searchInput = this.el.querySelector('#searchInput');
        if (searchInput) {
            searchInput.value = "";
        }
        this._clearResults();
    }
}

registry.category("public.interactions").add(
    "website_product_search_snippet.dynamic_search_snippet",
    DynamicSearchSnippet
);

