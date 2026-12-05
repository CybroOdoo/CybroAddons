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

export class CertificateGroupBy extends Interaction {
    static selector = ".search_group_by_certificates";
    dynamicContent = {
        "#group_select_certificates": {
            "t-on-change": this.onChangeCertificates,
        },
    };

    async onChangeCertificates(ev) {
        const searchValue = ev.currentTarget.value;
        if (searchValue !== "0") {
            const result = await this.waitFor(
                rpc("/certificatesgroupby", { search_value: searchValue })
            );
            const container = this.el
                .closest(".o_portal_wrap")
                ?.querySelector(".search_certificates");
            replacePortalContent(container, result);
        }
    }
}

registry
    .category("public.interactions")
    .add("certificate_license_expiry.certificate_group_by", CertificateGroupBy);
