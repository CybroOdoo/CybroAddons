import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class PortalDetails extends Interaction {
    static selector = ".product_search_bar";
    dynamicContent = {
        ".search_product_bar": { "t-on-keyup": this._onKeyUp },
    };

    /**
     * Handles the keyup event to filter table data.
     */
    _onKeyUp() {
        const input = this.el.querySelector("#searchBarInput");
        if (!input) return;
        const filter = input.value.toUpperCase();
        const table = this.el.querySelector("#category_table");
        if (!table) return;
        const tbody = table.querySelector("#category_table_body");
        if (!tbody) return;
        const tr = tbody.children;
        for (let i = 0; i < tr.length; i++) {
            let match = false;
            const td = tr[i].children;
            for (let j = 0; j < td.length; j++) {
                const txtValue = td[j].textContent || td[j].innerText;
                if (txtValue.toUpperCase().indexOf(filter) > -1) {
                    match = true;
                    break;
                }
            }
            tr[i].style.display = match ? "" : "none";
        }
    }
}

registry.category("public.interactions").add(
    "website_product_search_snippet.portal_details",
    PortalDetails
);

