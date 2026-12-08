/** @odoo-module **/
import { registry } from "@web/core/registry";
import { DivaRpcSnippet } from "./utils";

export class DivaFeaturedProduct extends DivaRpcSnippet {
    static selector = ".featured";
    static route = "/get_featured_product";
    static template = "theme_diva.diva_index_features";
}

export class DivaFeaturedProducts extends DivaRpcSnippet {
    static selector = ".featured_2";
    static route = "/get_featured_products";
    static template = "theme_diva.diva_index2_features";
}

registry.category("public.interactions").add("theme_diva.featured_product", DivaFeaturedProduct);
registry.category("public.interactions").add("theme_diva.featured_products", DivaFeaturedProducts);
