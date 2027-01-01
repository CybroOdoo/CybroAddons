import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const FEATURES = [
    { key: "stage", label: _t("Pipeline stages"), help: _t("A status bar and a kanban board") },
    { key: "user", label: _t("Responsible"), help: _t("Assign records to a user") },
    { key: "partner", label: _t("Contact"), help: _t("Link records to a contact") },
    { key: "date", label: _t("Date"), help: _t("A date on each record") },
    { key: "value", label: _t("Monetary value"), help: _t("An amount with its currency") },
    { key: "priority", label: _t("Priority"), help: _t("Stars to flag what matters") },
    { key: "notes", label: _t("Notes"), help: _t("A rich text tab") },
    { key: "active", label: _t("Archiving"), help: _t("Hide records without deleting them") },
    { key: "sequence", label: _t("Manual ordering"), help: _t("Drag records to sort them") },
    { key: "company", label: _t("Multi-company"), help: _t("Keep records per company") },
    { key: "chatter", label: _t("Chatter"), help: _t("Messages, notes and activities"), needsMail: true },
];
const ICONS = [
    "apps", "work", "business", "home", "group", "person", "star", "flag", "favorite", "bookmark",
    "label", "sell", "payments", "shopping_cart", "calendar_today", "schedule", "task", "assignment",
    "article", "checklist", "database", "widgets", "public", "location_on", "phone", "mail", "forum",
    "lightbulb", "settings", "print", "image", "show_chart", "pie_chart", "barcode", "crown", "tune",
];
const COLORS = [
    "#0F766E", "#16A34A", "#2563EB", "#7C3AED", "#DB2777", "#DC2626", "#EA580C", "#CA8A04", "#475569",
];

/** Creates an app (a menu with an icon and its first model) or a model. */
export class AppDialog extends Component {
    static template = "studio_community.AppDialog";
    static components = { Dialog };
    props = useProps({
        mode: t.selection(["app", "model"]),
        hasMail: t.boolean().optional(false),
        parentMenuId: t.or([t.number(), t.boolean()]).optional(false),
        onCreated: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.icons = ICONS;
        this.colors = COLORS;
        this.features = FEATURES.filter((feature) => !feature.needsMail || this.props.hasMail);
        this.state = proxy({
            name: "",
            modelName: "",
            icon: ICONS[0],
            color: COLORS[0],
            features: new Set(["stage", "user"]),
            isCreating: false,
        });
    }

    isApp() {
        return this.props.mode === "app";
    }

    getTitle() {
        return this.isApp() ? _t("New app") : _t("New model");
    }

    toggleFeature(key) {
        const features = new Set(this.state.features);
        if (features.has(key)) {
            features.delete(key);
        } else {
            features.add(key);
        }
        this.state.features = features;
    }

    async confirm() {
        const name = this.state.name.trim();
        if (!name) {
            this.notification.add(_t("Give it a name first."), { type: "warning" });
            return;
        }
        if (this.state.isCreating) {
            return;
        }
        this.state.isCreating = true;
        const features = [...this.state.features];
        try {
            const result = this.isApp()
                ? await this.orm.call("studio.model.builder", "create_app", [
                      {
                          name,
                          model_name: this.state.modelName.trim() || name,
                          icon: { name: this.state.icon, color: "#FFFFFF", background: this.state.color },
                          features,
                      },
                  ])
                : await this.orm.call("studio.model.builder", "create_model", [
                      { name, features, parent_menu_id: this.props.parentMenuId },
                  ]);
            this.props.close();
            this.props.onCreated(result);
        } finally {
            this.state.isCreating = false;
        }
    }
}
