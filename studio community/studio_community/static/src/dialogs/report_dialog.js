import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { StudioIcon } from "../icon/studio_icon";

const REPORT_BUILDER = "studio.report.builder";
const PRINTABLE_TYPES = [
    "char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime",
    "selection", "many2one", "many2many",
];

/** Lists the PDF reports of a model and builds simple new ones. */
export class ReportDialog extends Component {
    static template = "studio_community.ReportDialog";
    static components = { Dialog, StudioIcon };
    props = useProps({
        model: t.string(),
        onChanged: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({ reports: [], fields: [], name: "", selected: new Set() });
        this.load();
        this.orm
            .call(this.props.model, "fields_get", [], { attributes: ["string", "type"] })
            .then((fields) => {
                this.state.fields = Object.entries(fields)
                    .filter(([, field]) => PRINTABLE_TYPES.includes(field.type))
                    .map(([name, field]) => ({ name, string: field.string }))
                    .sort((a, b) => a.string.localeCompare(b.string));
            });
    }

    async load() {
        this.state.reports = await this.orm.call(REPORT_BUILDER, "get_reports", [this.props.model]);
    }

    toggleField(name) {
        const selected = new Set(this.state.selected);
        if (selected.has(name)) {
            selected.delete(name);
        } else {
            selected.add(name);
        }
        this.state.selected = selected;
    }

    async create() {
        if (!this.state.name.trim() || !this.state.selected.size) {
            this.notification.add(_t("Name the report and pick the fields to print."), { type: "warning" });
            return;
        }
        // keep the order the fields are listed in
        const fields = this.state.fields.map((field) => field.name).filter((name) => this.state.selected.has(name));
        await this.orm.call(REPORT_BUILDER, "create_report", [this.props.model, { name: this.state.name, fields }]);
        this.state.name = "";
        this.state.selected = new Set();
        this.props.onChanged();
        await this.load();
    }

    async remove(report) {
        await this.orm.call(REPORT_BUILDER, "delete_report", [report.id]);
        this.props.onChanged();
        await this.load();
    }
}
