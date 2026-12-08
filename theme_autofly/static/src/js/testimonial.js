/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";

let carouselCount = 0;

/** Client testimonial carousel: slides (3 testimonials each) come from /get_testimonial. */
export class AutoflyTestimonial extends Interaction {
    static selector = ".testimonial_carousel";

    async willStart() {
        try {
            this.slides = await this.waitFor(rpc("/get_testimonial"));
        } catch {
            this.slides = null;
        }
    }

    start() {
        if (!this.slides || !Object.keys(this.slides).length) {
            return;
        }
        this.removeChildren(this.el);
        this.renderAt(
            "theme_autofly.testimonial_snippet",
            {
                data: this.slides,
                uniq: `af${++carouselCount}`,
                range: (length) => Array.from({ length }, (_, index) => index + 1),
            },
            this.el
        );
    }
}

registry.category("public.interactions").add("theme_autofly.testimonial", AutoflyTestimonial);
