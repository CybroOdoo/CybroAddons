import { Component, proxy, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { AppDialog } from "../dialogs/app_dialog";
import { ModelPickerDialog } from "../dialogs/model_picker";
import { StudioIcon } from "../icon/studio_icon";
import { screenProps, StudioTopbar } from "../topbar/studio_topbar";
import { VIEW_TYPES } from "../utils/field_types";

const MENU_MANAGER = "studio.menu.manager";
const ACTION_VIEW_TYPES = VIEW_TYPES.filter((view) => view.type !== "search");

/** Menu editor: the apps, the menu tree of one app and the selected menu. */
export class StudioMenus extends Component {
    static template = "studio_community.StudioMenus";
    static components = { StudioIcon, StudioTopbar };
    props = useProps(screenProps);

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.menuService = useService("menu");
        this.actionViewTypes = ACTION_VIEW_TYPES;
        this.state = proxy({
            menus: [],
            appId: this.props.target?.appId || null,
            menuId: null,
            action: null,
            dropId: null,
            dropPosition: null,
            hasMail: false,
        });
        this.draggedId = null;
        this.load();
        this.orm.call("studio.model.builder", "get_home_data", []).then((home) => {
            this.state.hasMail = home.has_mail;
        });
    }

    // -------------------------------------------------------------------------
    // Data
    // -------------------------------------------------------------------------

    async load() {
        this.state.menus = await this.orm.call(MENU_MANAGER, "get_menus", []);
        const apps = this.getApps();
        if (!apps.some((app) => app.id === this.state.appId)) {
            this.state.appId = apps[0]?.id || null;
        }
        if (!this.getMenu(this.state.menuId)) {
            this.state.menuId = this.state.appId;
        }
        await this.loadAction();
    }

    async loadAction() {
        const menu = this.getSelected();
        this.state.action =
            menu?.action_model === "ir.actions.act_window"
                ? await this.orm.call(MENU_MANAGER, "get_action", [menu.action_id])
                : null;
    }

    async changed() {
        this.props.markDirty();
        await this.load();
        await this.menuService.reload();
    }

    getMenu(menuId) {
        return this.state.menus.find((menu) => menu.id === menuId) || null;
    }

    getApps() {
        return this.state.menus.filter((menu) => !menu.parent_id);
    }

    getChildren(menuId) {
        return this.state.menus.filter((menu) => menu.parent_id === menuId);
    }

    /** The menus of the current app as rows, each with its depth. */
    getRows(parentId = this.state.appId, depth = 0, rows = []) {
        for (const menu of this.getChildren(parentId)) {
            rows.push({ menu, depth });
            this.getRows(menu.id, depth + 1, rows);
        }
        return rows;
    }

    getSelected() {
        return this.getMenu(this.state.menuId);
    }

    getAppIcon(app) {
        const [icon, color, background] = (app.web_icon || "").split(",");
        return background ? { icon, color, background } : null;
    }

    // -------------------------------------------------------------------------
    // Selection
    // -------------------------------------------------------------------------

    async selectApp(appId) {
        this.state.appId = appId;
        this.state.menuId = appId;
        await this.loadAction();
    }

    async selectMenu(menuId) {
        this.state.menuId = menuId;
        await this.loadAction();
    }

    // -------------------------------------------------------------------------
    // Changes
    // -------------------------------------------------------------------------

    newApp() {
        this.dialog.add(AppDialog, {
            mode: "app",
            hasMail: this.state.hasMail,
            onCreated: async (result) => {
                this.state.appId = result.menu_id;
                this.state.menuId = result.menu_id;
                await this.changed();
            },
        });
    }

    async addMenu() {
        const parentId = this.state.menuId || this.state.appId;
        const menuId = await this.orm.call(MENU_MANAGER, "create_menu", [
            { name: _t("New menu"), parent_id: parentId },
        ]);
        this.state.menuId = menuId;
        await this.changed();
    }

    async rename(name) {
        const menu = this.getSelected();
        if (name.trim() && name.trim() !== menu.name) {
            await this.orm.call(MENU_MANAGER, "update_menu", [menu.id, { name }]);
            await this.changed();
        }
    }

    chooseModel() {
        const menu = this.getSelected();
        this.dialog.add(ModelPickerDialog, {
            title: _t("Records opened by %s", menu.name),
            onSelect: async (model) => {
                await this.orm.call(MENU_MANAGER, "update_menu", [menu.id, { model: model.model }]);
                await this.changed();
            },
        });
    }

    newModel() {
        const menu = this.getSelected();
        this.dialog.add(AppDialog, {
            mode: "model",
            hasMail: this.state.hasMail,
            parentMenuId: menu.id,
            onCreated: async (result) => {
                this.state.menuId = result.menu_id;
                await this.changed();
            },
        });
    }

    deleteMenu() {
        const menu = this.getSelected();
        const childCount = this.getRows(menu.id).length;
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete the menu %s?", menu.name),
            body: childCount
                ? _t("Its %s submenus are deleted with it. The records they open are kept.", childCount)
                : _t("The records it opens are kept."),
            confirmLabel: _t("Delete menu"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.call(MENU_MANAGER, "delete_menu", [menu.id]);
                this.state.menuId = menu.parent_id || null;
                await this.changed();
            },
            cancel: () => {},
        });
    }

    editViews() {
        const menu = this.getSelected();
        const viewType = this.getActionModes().find((mode) => VIEW_TYPES.some((view) => view.type === mode));
        this.props.navigate("editor", {
            model: menu.res_model,
            viewType: viewType || "form",
            viewId: false,
            actionId: menu.action_id,
        });
    }

    // -------------------------------------------------------------------------
    // Action of the selected menu
    // -------------------------------------------------------------------------

    getActionModes() {
        return (this.state.action?.view_mode || "").split(",").filter(Boolean);
    }

    async saveAction(values) {
        await this.orm.call(MENU_MANAGER, "update_action", [this.state.action.id, values]);
        await this.changed();
    }

    toggleMode(mode, checked) {
        const modes = this.getActionModes().filter((current) => current !== mode);
        if (checked) {
            // the form opens from the other views: keep it last
            const index = modes.indexOf("form");
            modes.splice(index === -1 ? modes.length : index, 0, mode);
        }
        if (modes.length) {
            this.saveAction({ view_mode: modes.join(",") });
        }
    }

    setActionValue(key, value) {
        if ((value || "") !== (this.state.action[key] || "")) {
            this.saveAction({ [key]: value });
        }
    }

    // -------------------------------------------------------------------------
    // Drag and drop
    // -------------------------------------------------------------------------

    onDragStart(ev, menu) {
        this.draggedId = menu.id;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", String(menu.id));
    }

    onDragEnd() {
        this.draggedId = null;
        this.state.dropId = null;
        this.state.dropPosition = null;
    }

    isDescendant(menuId, ancestorId) {
        for (let menu = this.getMenu(menuId); menu; menu = this.getMenu(menu.parent_id)) {
            if (menu.id === ancestorId) {
                return true;
            }
        }
        return false;
    }

    /**
     * @param {DragEvent} ev
     * @param {Object} menu row hovered
     * @param {boolean} allowInside whether dropping in the middle nests
     */
    onDragOver(ev, menu, allowInside) {
        const dragged = this.getMenu(this.draggedId);
        if (!dragged || this.isDescendant(menu.id, dragged.id)) {
            return;
        }
        // an app stays an app, a menu stays inside an app
        if (Boolean(dragged.parent_id) !== Boolean(menu.parent_id)) {
            return;
        }
        ev.preventDefault();
        const rect = ev.currentTarget.getBoundingClientRect();
        const ratio = (ev.clientY - rect.top) / rect.height;
        let position = ratio < 0.5 ? "before" : "after";
        if (allowInside && ratio > 0.3 && ratio < 0.7) {
            position = "inside";
        }
        this.state.dropId = menu.id;
        this.state.dropPosition = position;
    }

    async onDrop(ev) {
        ev.preventDefault();
        const dragged = this.getMenu(this.draggedId);
        const target = this.getMenu(this.state.dropId);
        const position = this.state.dropPosition;
        this.onDragEnd();
        if (!dragged || !target) {
            return;
        }
        const parentId = position === "inside" ? target.id : target.parent_id || false;
        const siblings = this.getChildren(parentId || false)
            .map((menu) => menu.id)
            .filter((menuId) => menuId !== dragged.id);
        if (position === "inside") {
            siblings.push(dragged.id);
        } else {
            const index = siblings.indexOf(target.id) + (position === "after" ? 1 : 0);
            siblings.splice(index, 0, dragged.id);
        }
        await this.orm.call(MENU_MANAGER, "move_menu", [dragged.id, parentId, siblings]);
        await this.changed();
    }

    getDropClass(menu) {
        return this.state.dropId === menu.id ? `o_studio_community_drop_${this.state.dropPosition}` : "";
    }
}
