import { registry } from "@web/core/registry";
import { Component, useProps, proxy, onWillStart } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

export class FugeProductSnippet extends Component {
    static template = "theme_fuge.product_snippet";
    props = useProps({});

    setup() {
        this.state = proxy({ main_products: [] });
        onWillStart(async () => {
            this.state.main_products = await rpc("/get_main_product", {});
        });
    }
}

registry.category("public_components").add("theme_fuge.FugeProductSnippet", FugeProductSnippet);
