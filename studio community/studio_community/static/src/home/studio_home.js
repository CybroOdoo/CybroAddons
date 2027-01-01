import { Component, proxy, signal, useListener, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { AppDialog } from "../dialogs/app_dialog";
import { ModelPickerDialog } from "../dialogs/model_picker";
import { StudioIcon } from "../icon/studio_icon";
import { screenProps, StudioTopbar } from "../topbar/studio_topbar";
import { VIEW_TYPES } from "../utils/field_types";

const KIND_ICONS = {
    view: "form",
    field: "field",
    model: "db",
    menu: "menu",
    access: "lock",
    report: "print",
};

export class StudioHome extends Component {
    static template = "studio_community.StudioHome";
    static components = { StudioIcon, StudioTopbar };
    props = useProps(screenProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menu = useService("menu");
        this.dialog = useService("dialog");
        this.searchRef = signal.ref();
        this.state = proxy({ search: "", data: null });
        this.quickActions = [
            { key: "app", label: _t("New app"), help: _t("A menu, a model and its views"), icon: "apps" },
            { key: "model", label: _t("New model"), help: _t("Store a new kind of record"), icon: "db" },
            { key: "field", label: _t("Add a field"), help: _t("On any model, from its form"), icon: "field" },
            { key: "menus", label: _t("Edit menus"), help: _t("Rename, reorder and add menus"), icon: "menu" },
            { key: "access", label: _t("Access rights"), help: _t("Who can read and change what"), icon: "lock" },
            { key: "export", label: _t("Export as module"), help: _t("Reuse it on another database"), icon: "package" },
        ];
        this.load();
        useListener(window, "keydown", (ev) => {
            if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
                ev.preventDefault();
                ev.stopPropagation();
                this.searchRef()?.focus();
            }
        }, { capture: true });
    }

    async load() {
        this.state.data = await this.orm.call("studio.model.builder", "get_home_data", []);
    }

    getApps() {
        const search = this.state.search.trim().toLowerCase();
        return this.menu
            .getApps()
            .filter((app) => !search || app.name.toLowerCase().includes(search))
            .map((app) => {
                const [icon, color, background] = (app.webIcon || "").split(",");
                return {
                    id: app.id,
                    name: app.name,
                    actionId: app.actionID,
                    image: app.webIconData || "",
                    icon: background ? { icon, color, background } : null,
                };
            });
    }

    getKindIcon(change) {
        return KIND_ICONS[change.kind] || "pencil";
    }

    formatDate(date) {
        return luxon.DateTime.fromSQL(date, { zone: "utc" }).toLocal().toRelative();
    }

    // -------------------------------------------------------------------------
    // Navigation
    // -------------------------------------------------------------------------

    async openApp(app) {
        if (app.actionId) {
            const action = await this.action.loadAction(app.actionId);
            if (action.type === "ir.actions.act_window" && action.res_model) {
                const viewType = (action.views || [])
                    .map(([, type]) => type)
                    .find((type) => VIEW_TYPES.some((view) => view.type === type));
                this.props.navigate("editor", {
                    model: action.res_model,
                    viewType: viewType || "form",
                    viewId: false,
                    actionId: action.id,
                });
                return;
            }
        }
        this.props.navigate("menus", { appId: app.id });
    }

    onSearchKeydown(ev) {
        const apps = this.getApps();
        if (ev.key === "Enter" && apps.length) {
            this.openApp(apps[0]);
        }
    }

    openEditor(model, viewType = "form", actionId = false) {
        this.props.navigate("editor", { model, viewType, viewId: false, actionId });
    }

    async onCreated(result) {
        this.props.markDirty();
        await this.menu.reload();
        this.openEditor(result.model, "form", result.action_id);
    }

    runQuickAction(key) {
        if (key === "app" || key === "model") {
            this.dialog.add(AppDialog, {
                mode: key,
                hasMail: Boolean(this.state.data?.has_mail),
                onCreated: (result) => this.onCreated(result),
            });
        } else if (key === "field") {
            this.dialog.add(ModelPickerDialog, {
                title: _t("Add a field to…"),
                onSelect: (model) => this.openEditor(model.model),
            });
        } else if (key === "menus") {
            this.props.navigate("menus");
        } else if (key === "access") {
            this.dialog.add(ModelPickerDialog, {
                title: _t("Access rights of…"),
                onSelect: (model) => this.props.navigate("access", { model: model.model }),
            });
        } else if (key === "export") {
            this.action.doAction("studio_community.studio_export_action");
        }
    }

    async undo(change) {
        await this.orm.call("studio.customization", "action_undo", [[change.id]]);
        this.props.markDirty();
        await this.load();
    }

    openHistory() {
        this.action.doAction("studio_community.studio_customization_action");
    }
}
