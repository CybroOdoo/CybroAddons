/** @odoo-module */

import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { Component, onMounted, usePlugin, useProps } from "@odoo/owl";
import { signal } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { UIPlugin } from "@web/core/ui/ui_plugin";
import { renderToFragment } from "@web/core/utils/render";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";



const actionRegistry = registry.category("actions");

/* Define a new component named 'PosReport' */
export class PosReport extends Component {
    props = useProps(standardActionServiceProps);
    setup() {
        super.setup(...arguments);

        this.orm = useService("orm");
        this.ui = usePlugin(UIPlugin);

        this.root = signal.ref(null);
        this.table = signal.ref(null);
        this.report = signal.ref(null);

        this.wizard_id =  this.props.action.context.wizard || null;

        onMounted(() => {
            this.start_function();
        });
    }

    // Start Function
    start_function() {
        var self = this;
        self.initial_render = true;

        this.orm.call("pos.report", "create", [{}]).then((res) => {
            self.wizard_id = res;
            self.load_data(self.initial_render);
        });
    }

    // Load Data function to load the data
    load_data(initial_render = true) {
        var self = this;
        let root = this.root()
        let table = this.table()

        self.orm.call("pos.report", "get_pos_report", [this.wizard_id])
            .then((datas) => {
                if (datas["orders"]) {
                    table.innerHTML = "";
                    table
                        .append(
                            renderToFragment("PosOrderTable", {
                                filter: datas["filters"],
                                order: datas["orders"],
                                report_lines: datas["report_lines"],
                                main_lines: datas["report_main_line"],
                            })
                        );
                }
            });
    }

    // Function to print the PDF report
    print_pdf(e) {
        e.preventDefault();

        var self = this;

        this.orm.call("pos.report", "get_pos_report", [self.wizard_id])
            .then((data) => {
                var action = {
                    type: "ir.actions.report",
                    report_type: "qweb-pdf",
                    report_name: "pos_report_generator.pos_order_report",
                    data: {
                        report_data: data,
                    },
                    context: {
                        active_model: "pos.report",
                        landscape: 1,
                        pos_order_report: true,
                    },
                    display_name: "PoS Order",
                };

                return this.env.services.action.doAction(action);
            });
    }

    // Function to print the xlsx report
    print_xlsx() {
        var self = this;

        this.orm.call("pos.report", "get_pos_report", [self.wizard_id])
            .then((data) => {
                var action = {
                    data: {
                        model: "pos.report",
                        options: JSON.stringify(data["orders"]),
                        output_format: "xlsx",
                        report_data: JSON.stringify(data["report_lines"]),
                        report_name: "PoS Report",
                        dfr_data: JSON.stringify(data),
                    },
                };

                self.downloadXlsx(action);
            });
    }

    // Xlsx download function
    async downloadXlsx(action) {
        this.ui.block();
        try {
            await download({
                url: "/pos_dynamic_xlsx_reports",
                data: action.data,
            });
        } finally {
            this.ui.unblock();
        }
    }

    // Function to apply the filters
    apply_filter() {
        var self = this;
        var filter_data_selected = {};
        const root = this.root()

        // Get the value of the date_from input element
        if (document.querySelector(".date_from").value) {
            filter_data_selected.date_from =
                document.querySelector(".date_from").value;
        }

        if (document.querySelector(".date_to").value) {
            filter_data_selected.date_to =
                document.querySelector(".date_to").value;
        }

        self.initial_render = false;

        if (this.report) {
            var report_res = document.querySelector("#report_res");

            filter_data_selected.report_type =
                document.querySelector(".report_type").value;

            report_res.value =
                 document.querySelector(".report_type").value;

            if (report_res.value == "report_by_order") {
                report_res.innerHTML = "Report by Order";
            } else if (report_res.value == "report_by_product") {
                report_res.innerHTML = "Report by Product";
            } else if (report_res.value == "report_by_order_detail") {
                report_res.innerHTML = "Report by Order Detail";
            } else if (report_res.value == "report_by_categories") {
                report_res.innerHTML = "Report by Category";
            } else if (report_res.value == "report_by_salesman") {
                report_res.innerHTML = "Report by Salesperson";
            } else {
                report_res.innerHTML = "Report by Payment";
            }

            if (
                 document.querySelector(".report_type").value == ""
            ) {
                report_res.innerHTML = "Report by Order";
            }
        }

        self.orm.call(
            "pos.report",
            "write",
            [self.wizard_id, filter_data_selected]
        ).then((res) => {
            self.initial_render = false;
            self.load_data(self.initial_render);
        });
    }
}

PosReport.template = "PosReport";

actionRegistry.add("pos_r", PosReport);
