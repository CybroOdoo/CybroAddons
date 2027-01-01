import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { StudioIcon } from "../icon/studio_icon";
import { screenProps, StudioTopbar } from "../topbar/studio_topbar";

const ACCESS_MANAGER = "studio.access.manager";
const OPERATIONS = [
    { letter: "r", label: _t("Read") },
    { letter: "c", label: _t("Create") },
    { letter: "u", label: _t("Update") },
    { letter: "d", label: _t("Delete") },
];

export class AccessTable extends Component {
    static template = "studio_community.AccessTable";
    static components = { StudioIcon };
    props = useProps({
        screen: t.any(),
        heading: t.string(),
        accesses: t.array(),
    });
}

/**
 * Access rights of a model. Permissions grant operations to a group, possibly
 * on some records only; restrictions narrow what everybody can reach.
 */
export class StudioAccess extends Component {
    static template = "studio_community.StudioAccess";
    static components = { AccessTable, StudioIcon, StudioTopbar };
    props = useProps(screenProps);

    setup() {
        this.orm = useService("orm");
        this.operations = OPERATIONS;
        this.groupHeading = _t("Group");
        this.restrictionHeading = _t("Applies to");
        this.state = proxy({ data: null, groups: [] });
        this.load();
        this.orm.searchRead("res.groups", [], ["full_name"], { order: "full_name" }).then((groups) => {
            this.state.groups = groups;
        });
    }

    getModel() {
        return this.props.target.model;
    }

    editViews() {
        this.props.navigate("editor", {
            model: this.getModel(),
            viewType: "form",
            viewId: false,
            actionId: false,
        });
    }

    async load() {
        this.state.data = await this.orm.call(ACCESS_MANAGER, "get_access", [this.getModel()]);
    }

    getPermissions() {
        return this.state.data.accesses.filter((access) => access.group_id);
    }

    getRestrictions() {
        return this.state.data.accesses.filter((access) => !access.group_id);
    }

    async save(values) {
        await this.orm.call(ACCESS_MANAGER, "save_access", [this.getModel(), values]);
        this.props.markDirty();
        await this.load();
    }

    toggleOperation(access, letter, checked) {
        const letters = new Set(access.operation);
        if (checked) {
            letters.add(letter);
        } else {
            letters.delete(letter);
        }
        if (!letters.size) {
            // an access allowing nothing is a deactivated access
            this.save({ id: access.id, active: false });
            return;
        }
        this.save({ id: access.id, operation: [...letters].join("") });
    }

    setDomain(access, domain) {
        if ((domain || "").trim() !== access.domain) {
            this.save({ id: access.id, domain });
        }
    }

    addPermission(ev) {
        const groupId = Number(ev.target.value);
        ev.target.value = "";
        if (groupId) {
            this.save({ group_id: groupId, operation: "r" });
        }
    }

    addRestriction() {
        this.save({ operation: "crud", domain: "[('create_uid', '=', user.id)]" });
    }

    async remove(access) {
        await this.orm.call(ACCESS_MANAGER, "delete_access", [this.getModel(), access.id]);
        this.props.markDirty();
        await this.load();
    }
}
