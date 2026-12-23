import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { SearchBar } from "@website/snippets/s_searchbar/search_bar";
import { SearchBarResults } from "@website/snippets/s_searchbar/search_bar_results";
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { verifyHttpsUrl } from "@website/utils/misc";

const htmlFields = ["description", "detail", "detail_extra", "detail_strike", "extra_link", "name"];
const isKidsCareSearch = (interaction) => interaction.el.classList.contains("kids-care-header-search");

// Use the native debouncing, request cancellation and focus lifecycle. Adapt only
// this theme's forms to the inline list used by the original Odoo 19 theme.
patch(SearchBar.prototype, {
    setup() {
        super.setup();
        if (isKidsCareSearch(this)) {
            this.inputEl.setAttribute("aria-autocomplete", "list");
            this.inputEl.setAttribute("aria-expanded", "false");
            Object.assign(this.options, {
                displayImage: true,
                displayDescription: true,
                displayExtraLink: true,
                displayDetail: true,
                renderTemplate: false,
                kidsCareSearch: true,
            });
        }
    },
    switchInputToModal(ev) {
        if (!isKidsCareSearch(this)) return super.switchInputToModal(ev);
    },
    async fetch() {
        if (!isKidsCareSearch(this)) return super.fetch();
        const response = await rpc("/website/snippet/autocomplete", {
            search_type: this.searchType,
            term: this.inputEl.value,
            order: this.order,
            limit: this.limit,
            max_nb_chars: Math.round(Math.max(this.autocompleteMinWidth, this.el.clientWidth) * 0.22),
            options: this.options,
        });
        const groups = response.results || {};
        let results = Array.isArray(groups) ? groups : Object.values(groups).flatMap(group => group.data || []);
        if (this.searchType === "all") {
            const plainName = result => {
                const text = document.createElement("div");
                text.innerHTML = result.name || "";
                return text.textContent.trim();
            };
            const descending = this.order?.includes("name desc");
            results.sort((a, b) => (plainName(a) > plainName(b) ? 1 : plainName(a) < plainName(b) ? -1 : 0) * (descending ? -1 : 1));
        }
        results = results.slice(0, this.limit);
        for (const result of results) {
            const isCategory = result._icon === "folder" || result.website_url?.startsWith("/shop/category/");
            if (isCategory) {
                result.image_url = "";
                result.description = "";
                result.search_item_metadata = "";
                result.detail = "";
                result.detail_strike = "";
                result.extra_link = "";
            } else {
                result.detail = result.detail || result.search_item_metadata;
            }
            result.description = result.description || result.description_sale;
            // These fields are escaped/highlighted by Odoo's autocomplete endpoint,
            // matching the original Odoo 19 SearchBar rendering contract.
            for (const field of htmlFields) {
                if (result[field]) result[field] = markup(result[field]);
            }
        }
        return {
            ...response,
            results,
            parts: {
                ...response.parts,
                detail: results.some(result => !!result.detail),
                description: results.some(result => !!result.description),
            },
        };
    },
    render(response) {
        if (!isKidsCareSearch(this)) return super.render(response);
        const previous = this.menuEl;
        if (previous) this.services["public.interactions"].stopInteractions(previous);
        this.menuEl = null;
        if (response && this.limit) {
            this.menuEl = this.renderAt("theme_kids_care.search_autocomplete", {
                results: response.results,
                parts: response.parts,
                hasMoreResults: response.results.length < response.results_count,
                search: this.inputEl.value,
                fuzzySearch: response.fuzzy_search,
                widget: this.options,
            }, this.el)[0];
            this.menuEl.setAttribute("aria-live", "polite");
        }
        this.hasDropdown = !!response;
        this.inputEl.setAttribute("aria-expanded", String(this.hasDropdown));
        previous?.remove();
    },
    updateButtonContent(count) {
        if (!isKidsCareSearch(this)) return super.updateButtonContent(count);
        this.resultsEl.classList.add("d-none");
        this.spinnerEl.classList.add("d-none");
        this.iconEl.classList.remove("d-none");
    },
    onKeydown(ev) {
        if (!isKidsCareSearch(this) || !["ArrowUp", "ArrowDown"].includes(ev.key)) {
            return super.onKeydown(ev);
        }
        ev.preventDefault();
        if (!this.menuEl) return;
        const items = [this.inputEl, ...this.menuEl.querySelectorAll("li > a, button[type='submit']")];
        const index = Math.max(0, items.indexOf(document.activeElement));
        const delta = ev.key === "ArrowUp" ? items.length - 1 : 1;
        items[(index + delta) % items.length].focus();
    },
});

patch(SearchBarResults.prototype, {
    setup() {
        super.setup();
        if (this.searchBarEl.classList.contains("kids-care-header-search")) {
            this.autocompleteMinWidth = Math.min(300, document.documentElement.clientWidth - 48);
        }
    },
    onKeydown(ev) {
        if (!this.searchBarEl.classList.contains("kids-care-header-search")) return super.onKeydown(ev);
        if (ev.key === "Escape") {
            this.inputEl.focus();
            this.inputEl.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        } else if (["ArrowUp", "ArrowDown"].includes(ev.key)) {
            ev.preventDefault();
            const items = [this.inputEl, ...this.el.querySelectorAll("li > a, button[type='submit']")];
            const index = Math.max(0, items.indexOf(document.activeElement));
            const delta = ev.key === "ArrowUp" ? items.length - 1 : 1;
            items[(index + delta) % items.length].focus();
        }
    },
});

class KidsCareSearchLinks extends Interaction {
    static selector = ".kids-care-results-list";
    dynamicContent = {
        "button.extra_link": { "t-on-click.prevent": this.openExtraLink },
    };
    openExtraLink(ev) {
        window.location.href = verifyHttpsUrl(ev.currentTarget.dataset.target);
    }
}
registry.category("public.interactions").add("theme_kids_care.search_links", KidsCareSearchLinks);
