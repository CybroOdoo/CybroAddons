/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";

/**
 * Latest blog posts snippet: the posts are refreshed from /blog_snippet.
 * Scoped to `.blog_index` so the /blog listing page (which also uses a
 * `.blog_wrapper` container) is left untouched.
 */
export class AutoflyLatestBlog extends Interaction {
    static selector = ".blog_index .blog_wrapper";

    async willStart() {
        try {
            this.blogData = await this.waitFor(rpc("/blog_snippet"));
        } catch {
            this.blogData = null;
        }
    }

    start() {
        if (!this.blogData?.length) {
            return;
        }
        this.removeChildren(this.el);
        this.renderAt("theme_autofly.blog_snippet", { blog_data: this.blogData }, this.el);
    }
}

registry.category("public.interactions").add("theme_autofly.latest_blog", AutoflyLatestBlog);
