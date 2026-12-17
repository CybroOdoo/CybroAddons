/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class SaleReturn extends Interaction {
    static selector = ".sale_return_template";

    dynamicContent = {
        "#hidden_box_btn": {
            "t-on-click": this._onClickShowModal,
        },
        "#product": {
            "t-on-change": this._onChangeProduct,
        },
    };

    /**
     * Show the modal
     */
    _onClickShowModal() {
        this.el.querySelector("#hidden_box").classList.add("show");
        this.el.querySelector("#hidden_box").style.display = "block";
    }

    /**
     * Change submit button visibility when product changes
     */
    _onChangeProduct() {
        const product = this.el.querySelector("#product");
        const buttonSubmit = this.el.querySelector("#submit");

        if (!product || !buttonSubmit) {
            return;
        }

        if (product.value === "none") {
            buttonSubmit.classList.add("d-none");
        } else {
            buttonSubmit.classList.remove("d-none");
        }
    }
}

registry.category("public.interactions").add("all_in_one_website_kit.sale_return", SaleReturn);
