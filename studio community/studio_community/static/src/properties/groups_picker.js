import { Component, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { StudioIcon } from "../icon/studio_icon";

let groupsPromise = null;

/** Restricts an element to user groups, stored as external ids in `groups`. */
export class GroupsPicker extends Component {
    static template = "studio_community.GroupsPicker";
    static components = { StudioIcon };
    props = useProps({
        value: t.string(),
        onChange: t.function(),
    });

    setup() {
        const orm = useService("orm");
        this.state = proxy({ groups: [] });
        // loaded in the background: the panel is redrawn on every change of
        // the view and must not wait for this list
        groupsPromise ??= orm.call("studio.view.editor", "get_groups", []);
        groupsPromise.then((groups) => {
            this.state.groups = groups;
        });
    }

    getSelectedIds() {
        return this.props.value
            .split(",")
            .map((xmlId) => xmlId.trim())
            .filter(Boolean);
    }

    getSelected() {
        const byXmlId = Object.fromEntries(this.state.groups.map((group) => [group.xml_id, group]));
        return this.getSelectedIds().map((xmlId) => byXmlId[xmlId] || { xml_id: xmlId, name: xmlId });
    }

    getAvailable() {
        const selected = new Set(this.getSelectedIds());
        return this.state.groups.filter((group) => !selected.has(group.xml_id));
    }

    add(ev) {
        const xmlId = ev.target.value;
        ev.target.value = "";
        if (xmlId) {
            this.props.onChange([...this.getSelectedIds(), xmlId].join(","));
        }
    }

    remove(xmlId) {
        this.props.onChange(
            this.getSelectedIds()
                .filter((selected) => selected !== xmlId)
                .join(",")
        );
    }
}
