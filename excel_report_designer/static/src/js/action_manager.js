/** @odoo-module **/
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

// Report handler for Excel Report Designer
registry.category("ir.actions.report handlers").add("excel_report_designer_xlsx", async (action, options, env) => {
    if (action.report_type === "xlsx" && ["report.excel", "excel.report.wizards"].includes(action.data?.model)) {
        env?.services?.ui?.block();
        try {
            await download({
                url: "/excel_report_designer/xlsx_reports",
                data: action.data,
            });
        } finally {
            env?.services?.ui?.unblock();
        }
        return true;
    }
});
