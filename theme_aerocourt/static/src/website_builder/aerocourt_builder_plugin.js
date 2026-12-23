/**
 * AeroCourt in the website builder: binds the option templates of
 * session_card_option.xml to the session cards, time slots and testimonials.
 */
import { BaseOptionComponent } from "@html_builder/core/utils";
import { SNIPPET_SPECIFIC } from "@html_builder/utils/option_sequence";
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { registry } from "@web/core/registry";

export class AerocourtSessionCardOption extends BaseOptionComponent {
    static template = "theme_aerocourt.SessionCardOption";
    static selector = ".ac-session-card";
}

export class AerocourtTimeSlotOption extends BaseOptionComponent {
    static template = "theme_aerocourt.TimeSlotOption";
    static selector = ".ac-time-chip";
}

export class AerocourtTestimonialOption extends BaseOptionComponent {
    static template = "theme_aerocourt.TestimonialOption";
    static selector = ".ac-testimonial";
}

export class AerocourtBuilderPlugin extends Plugin {
    static id = "aerocourtBuilder";
    resources = {
        builder_options: [
            AerocourtSessionCardOption,
            AerocourtTimeSlotOption,
            AerocourtTestimonialOption,
        ].map((option) => withSequence(SNIPPET_SPECIFIC, option)),
    };
}

registry.category("website-plugins").add(AerocourtBuilderPlugin.id, AerocourtBuilderPlugin);
