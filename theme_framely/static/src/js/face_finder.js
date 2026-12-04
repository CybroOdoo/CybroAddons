/**
 * Framely face shape finder.
 *
 * When the visitor picks a face shape, shows the advice stored on the shape
 * button (data-note, data-best), lists the suited frame shapes as links to the
 * shop search and points the call to action to the best match.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class FaceFinder extends Interaction {
    static selector = ".s_framely_face_finder";
    dynamicContent = {
        ".s_framely_face_finder_shape": {
            "t-on-click": this.onShapeClick,
            "t-att-aria-pressed": (el) => String(el === this.selectedEl),
            "t-att-class": (el) => ({ active: el === this.selectedEl }),
        },
        ".s_framely_face_finder_idle": {
            "t-att-class": () => ({ "d-none": !!this.selectedEl }),
        },
        ".s_framely_face_finder_match": {
            "t-att-class": () => ({ "d-none": !this.selectedEl }),
        },
        ".s_framely_face_finder_note": {
            "t-out": () => this.selectedEl?.dataset.note || Interaction.INITIAL_VALUE,
        },
        ".s_framely_face_finder_result_sub": {
            "t-out": () =>
                this.selectedEl
                    ? this.selectedEl.textContent.trim()
                    : Interaction.INITIAL_VALUE,
        },
        ".s_framely_face_finder_cta": {
            "t-att-href": () =>
                this.frameShapes.length
                    ? this.getSearchUrl(this.frameShapes[0])
                    : Interaction.INITIAL_VALUE,
        },
    };

    setup() {
        this.selectedEl = null;
        this.frameShapes = [];
        this.shapeLinkEls = [];
    }

    /**
     * Select the clicked face shape and render its suited frame shapes.
     *
     * @param {MouseEvent} ev
     */
    onShapeClick(ev) {
        this.selectedEl = ev.currentTarget;
        this.frameShapes = (this.selectedEl.dataset.best || "")
            .split("·")
            .map((shape) => shape.trim())
            .filter(Boolean);
        for (const linkEl of this.shapeLinkEls) {
            linkEl.remove();
        }
        this.shapeLinkEls = this.renderAt(
            "theme_framely.FaceFinderShapes",
            {
                shapes: this.frameShapes.map((shape) => ({
                    name: shape,
                    url: this.getSearchUrl(shape),
                })),
            },
            this.el.querySelector(".s_framely_face_finder_best")
        );
    }

    /**
     * @param {string} shape
     * @returns {string} the shop search URL of a frame shape
     */
    getSearchUrl(shape) {
        return `/shop?search=${encodeURIComponent(shape.toLowerCase())}`;
    }
}

registry.category("public.interactions").add("theme_framely.face_finder", FaceFinder);
