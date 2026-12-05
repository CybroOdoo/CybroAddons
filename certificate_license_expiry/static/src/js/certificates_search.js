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

export class CertificateSearch extends Interaction {
    static selector = ".search_group_by_certificates";
    dynamicContent = {
        "#search_certificates": {
            "t-on-click": this.onClickCertificates,
        },
        "#certificates_search_box": {
            "t-on-input": this.onInputCertificates,
        },
    };

    async onClickCertificates() {
        const searchValue = this.el.querySelector("#certificates_search_box")?.value || "";
        const result = await this.waitFor(
            rpc("/certificatesearch", { search_value: searchValue })
        );
        const container = this.el
            .closest(".o_portal_wrap")
            ?.querySelector(".search_certificates");
        replacePortalContent(container, result);
    }

    async onInputCertificates(ev) {
        if (ev.currentTarget.value === "") {
            const result = await this.waitFor(rpc("/certificatesearch", {}));
            const container = this.el
                .closest(".o_portal_wrap")
                ?.querySelector(".search_certificates");
            replacePortalContent(container, result);
        }
    }
}

registry
    .category("public.interactions")
    .add("certificate_license_expiry.certificate_search", CertificateSearch);
