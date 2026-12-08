/** @odoo-module **/
import { Interaction } from "@web/public/interaction";
import { rpc } from "@web/core/network/rpc";
import { renderToFragment } from "@web/core/utils/render";

/**
 * Minimal helper around the jQuery based Owl Carousel plugin (bundled with the
 * theme, see static/lib/jquery).
 */
export function initOwlCarousel(el, options) {
    const $ = window.jQuery;
    if (!$ || !$.fn.owlCarousel) {
        return false;
    }
    $(el).owlCarousel(options);
    return true;
}

export function destroyOwlCarousel(el) {
    const $ = window.jQuery;
    if ($ && $.fn.owlCarousel) {
        $(el).trigger("destroy.owl.carousel");
    }
}

/**
 * Base interaction for static carousels already present in the page markup.
 * Subclasses only define `selector` and `carouselOptions`.
 */
export class DivaOwlCarousel extends Interaction {
    static carouselOptions = {};

    start() {
        if (initOwlCarousel(this.el, this.constructor.carouselOptions)) {
            this.registerCleanup(() => destroyOwlCarousel(this.el));
        }
    }
}

/**
 * Base interaction for snippets whose content is rendered on the client from
 * a JSON route and a QWeb template.
 */
export class DivaRpcSnippet extends Interaction {
    static route = "";
    static template = "";

    async willStart() {
        try {
            this.data = await this.waitFor(rpc(this.constructor.route, {}));
        } catch {
            // Keep the static placeholder content if the request fails.
            this.data = null;
        }
    }

    getRenderContext(data) {
        return data;
    }

    start() {
        if (!this.data) {
            return;
        }
        const previousChildren = [...this.el.childNodes];
        this.el.replaceChildren(
            renderToFragment(this.constructor.template, this.getRenderContext(this.data))
        );
        this.registerCleanup(() => this.el.replaceChildren(...previousChildren));
    }
}

/**
 * Fetch a server-rendered HTML fragment and put it inside `el`.
 * The previous content is restored when the interaction is destroyed.
 */
export async function loadHtmlInto(interaction, url) {
    const response = await interaction.waitFor(fetch(url, { credentials: "same-origin" }));
    if (!response.ok) {
        return null;
    }
    const html = await interaction.waitFor(response.text());
    const previousChildren = [...interaction.el.childNodes];
    const fragment = document.createRange().createContextualFragment(html);
    interaction.el.replaceChildren(fragment);
    interaction.registerCleanup(() => interaction.el.replaceChildren(...previousChildren));
    return interaction.el;
}
