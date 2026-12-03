/** @odoo-module **/
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

// Report handler for Survey XLSX Report
registry.category("ir.actions.report handlers").add("survey_export_xlsx", async (action, options, env) => {
    if (action.report_type === 'xlsx' && action.data?.model === 'survey.xlsx.report') {
        env?.services?.ui?.block();
        try {
            await download({
                url: '/survey_export_xlsx/xlsx_reports',
                data: action.data,
            });
        } finally {
            env?.services?.ui?.unblock();
        }
        return true;
    }
});
