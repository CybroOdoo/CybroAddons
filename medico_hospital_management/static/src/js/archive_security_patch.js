/** @odoo-module **/

import { onWillStart } from "@odoo/owl";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";
import { FormController } from "@web/views/form/form_controller";
import { KanbanController } from "@web/views/kanban/kanban_controller";

/**
 * Ensure archive and unarchive actions in standard Odoo views (List, Form, Kanban)
 * are only available when the user has write/modify permissions on the target model.
 * This prevents non-manager users (e.g., doctors viewing lab test types or wards)
 * from seeing the Archive option in the Actions menu and triggering access errors.
 */

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        this.canArchive = true;
        onWillStart(async () => {
            const resModel = this.props.resModel;
            if (resModel) {
                this.canArchive = await user.checkAccessRight(resModel, "write").catch(() => false);
            }
        });
    },

    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems();
        if (items.archive) {
            const origArchive = items.archive.isAvailable;
            items.archive.isAvailable = () => origArchive() && this.canArchive;
        }
        if (items.unarchive) {
            const origUnarchive = items.unarchive.isAvailable;
            items.unarchive.isAvailable = () => origUnarchive() && this.canArchive;
        }
        return items;
    },
});

patch(KanbanController.prototype, {
    setup() {
        super.setup(...arguments);
        this.canArchive = true;
        onWillStart(async () => {
            const resModel = this.props.resModel;
            if (resModel) {
                this.canArchive = await user.checkAccessRight(resModel, "write").catch(() => false);
            }
        });
    },

    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems();
        if (items.archive) {
            const origArchive = items.archive.isAvailable;
            items.archive.isAvailable = () => origArchive() && this.canArchive;
        }
        if (items.unarchive) {
            const origUnarchive = items.unarchive.isAvailable;
            items.unarchive.isAvailable = () => origUnarchive() && this.canArchive;
        }
        return items;
    },
});

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.canArchive = true;
        onWillStart(async () => {
            const resModel = this.props.resModel;
            if (resModel) {
                this.canArchive = await user.checkAccessRight(resModel, "write").catch(() => false);
            }
        });
    },

    get archiveEnabled() {
        return super.archiveEnabled && this.canArchive;
    },
});
