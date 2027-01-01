import { Component, t, useProps } from "@odoo/owl";
import { StudioIcon } from "../icon/studio_icon";

export const screenProps = {
    navigate: t.function(),
    markDirty: t.function(),
    close: t.function(),
    target: t.any().optional(),
};

export class StudioTopbar extends Component {
    static template = "studio_community.StudioTopbar";
    static components = { StudioIcon };
    props = useProps({
        navigate: t.function(),
        close: t.function(),
        active: t.string().optional(""),
        slots: t.object().optional(),
    });
}
