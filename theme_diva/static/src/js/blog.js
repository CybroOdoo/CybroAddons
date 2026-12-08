/** @odoo-module **/
import { registry } from "@web/core/registry";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { DivaRpcSnippet } from "./utils";

function getBackground(coverProperties) {
    try {
        return JSON.parse(coverProperties)["background-image"];
    } catch {
        return "";
    }
}

function changeDateFormat(value) {
    if (!value) {
        return "";
    }
    return deserializeDateTime(value).toFormat("MMM dd yyyy");
}

export class DivaBlogIndex3 extends DivaRpcSnippet {
    static selector = ".blog_index";
    static route = "/get_blog_post";
    static template = "theme_diva.diva_index3_blog_snippet";

    getRenderContext(data) {
        return { posts_recent: data.posts_recent, getBackground, changeDateFormat };
    }
}

export class DivaBlogIndex2 extends DivaRpcSnippet {
    static selector = ".blog_2";
    static route = "/get_blog_posts";
    static template = "theme_diva.diva_index2_blog";

    getRenderContext(data) {
        return { posts_recent: data.posts_recent, getBackground, changeDateFormat };
    }
}

registry.category("public.interactions").add("theme_diva.blog_index3", DivaBlogIndex3);
registry.category("public.interactions").add("theme_diva.blog_index2", DivaBlogIndex2);
