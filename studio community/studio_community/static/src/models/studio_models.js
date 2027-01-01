import { Component, proxy, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { AppDialog } from "../dialogs/app_dialog";
import { ModelPickerDialog } from "../dialogs/model_picker";
import { ReportDialog } from "../dialogs/report_dialog";
import { StudioIcon } from "../icon/studio_icon";
import { screenProps, StudioTopbar } from "../topbar/studio_topbar";

const MODEL_BUILDER = "studio.model.builder";

/** The models created with Studio, and a way into any other model. */
export class StudioModels extends Component {
    static template = "studio_community.StudioModels";
    static components = { StudioIcon, StudioTopbar };
    props = useProps(screenProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.menu = useService("menu");
        this.notification = useService("notification");
        this.state = proxy({ models: [], home: null });
        this.load();
    }

    async load() {
        const [models, home] = await Promise.all([
            this.orm.call(MODEL_BUILDER, "get_custom_models", []),
            this.orm.call(MODEL_BUILDER, "get_home_data", []),
        ]);
        this.state.models = models;
        this.state.home = home;
    }

    newModel() {
        this.dialog.add(AppDialog, {
            mode: "model",
            hasMail: Boolean(this.state.home?.has_mail),
            onCreated: async (result) => {
                this.props.markDirty();
                await this.menu.reload();
                this.editViews(result.model);
            },
        });
    }

    /** Pick a model among all those of the database, then open `purpose` on it. */
    pickModel(purpose) {
        const purposes = {
            views: [_t("Customise the views of…"), (model) => this.editViews(model)],
            access: [_t("Access rights of…"), (model) => this.editAccess(model)],
            reports: [_t("PDF reports of…"), (model) => this.openReports(model)],
            automations: [_t("Automations of…"), (model) => this.openAutomations(model)],
        };
        const [title, open] = purposes[purpose];
        this.dialog.add(ModelPickerDialog, { title, onSelect: (model) => open(model.model) });
    }

    editViews(model) {
        this.props.navigate("editor", { model, viewType: "form", viewId: false, actionId: false });
    }

    editAccess(model) {
        this.props.navigate("access", { model });
    }

    openReports(model) {
        this.dialog.add(ReportDialog, { model, onChanged: () => this.props.markDirty() });
    }

    openAutomations(model) {
        if (!this.state.home?.has_automation) {
            this.notification.add(_t("Install the Automation Rules app to automate this model."), {
                type: "info",
            });
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Automation Rules"),
            res_model: "base.automation",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [["model_id.model", "=", model]],
            context: { default_model_name: model },
        });
    }

    deleteModel(model) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete the model %s?", model.name),
            body: _t(
                "Its %s records, its views, its menus and the fields linking to it are deleted for good.",
                model.record_count
            ),
            confirmLabel: _t("Delete model"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.call(MODEL_BUILDER, "delete_model", [model.model]);
                this.props.markDirty();
                await Promise.all([this.load(), this.menu.reload()]);
            },
            cancel: () => {},
        });
    }
}
