import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

function replacePortalContent(container, html) {
    if (!container) {
        return;
    }
    const parsed = new DOMParser().parseFromString(html, "text/html");
    const inner = parsed.body.firstElementChild;
    if (inner && inner.classList.contains(container.className.split(" ")[0])) {
        container.replaceChildren(...inner.childNodes);
    } else {
        container.replaceChildren(...parsed.body.childNodes);
    }
}

export class LicenseGroupBy extends Interaction {
    static selector = ".search_group_by_license";
    dynamicContent = {
        "#group_select_license": {
            "t-on-change": this.onChangeLicense,
        },
    };

    async onChangeLicense(ev) {
        const searchValue = ev.currentTarget.value;
        if (searchValue !== "0") {
            const result = await this.waitFor(
                rpc("/licensegroupby", { search_value: searchValue })
            );
            const container = this.el
                .closest(".o_portal_wrap")
                ?.querySelector(".search_license");
            replacePortalContent(container, result);
        }
    }
}

registry
    .category("public.interactions")
    .add("certificate_license_expiry.license_group_by", LicenseGroupBy);
