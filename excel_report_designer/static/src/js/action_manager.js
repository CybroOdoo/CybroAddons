/** @odoo-module **/
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { _t } from "@web/core/l10n/translation";

// Action handler for excel_report_designer xlsx reports.
registry.category("ir.actions.report handlers").add("excel_report_designer_xlsx", async function (action, options, env) {
    const designerModels = ["report.excel", "excel.report.wizards"];
    if (action.report_type === "xlsx" && action.data && designerModels.includes(action.data.model)) {
        env.services.ui.block();
        try {
            await download({
                url: "/advanced_excel_reports/xlsx_reports",
                data: action.data,
            });
        } catch (error) {
            env.services.notification?.add(
                error?.data?.message || _t("Could not download the XLSX report."),
                { type: "danger", sticky: true }
            );
        } finally {
            env.services.ui.unblock();
        }
        return true;
    }
});

