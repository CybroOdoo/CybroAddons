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

export class LicenseSearch extends Interaction {
    static selector = ".search_group_by_license";
    dynamicContent = {
        "#search_license": {
            "t-on-click": this.onClickLicense,
        },
        "#license_search_box": {
            "t-on-input": this.onInputLicense,
        },
    };

    async onClickLicense() {
        const searchValue = this.el.querySelector("#license_search_box")?.value || "";
        const result = await this.waitFor(
            rpc("/licensesearch", { search_value: searchValue })
        );
        const container = this.el
            .closest(".o_portal_wrap")
            ?.querySelector(".search_license");
        replacePortalContent(container, result);
    }

    async onInputLicense(ev) {
        if (ev.currentTarget.value === "") {
            const result = await this.waitFor(rpc("/licensesearch", {}));
            const container = this.el
                .closest(".o_portal_wrap")
                ?.querySelector(".search_license");
            replacePortalContent(container, result);
        }
    }
}

registry
    .category("public.interactions")
    .add("certificate_license_expiry.license_search", LicenseSearch);
