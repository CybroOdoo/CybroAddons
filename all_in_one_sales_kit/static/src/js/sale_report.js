/** @odoo-module */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { download } from "@web/core/network/download";
import { Component, onMounted, proxy, signal } from "@odoo/owl";

export class SaleReport extends Component {
    setup(){
        this.state = proxy({
            rpt_type: 'report_by_order',
            data:{},
            })
            this.action = useService("action");
            this.ReportRes = signal.ref();
            this.ReportType = signal.ref();
            this.DateFrom = signal.ref();
            this.DateTo = signal.ref();
            this.orm = useService("orm");
            onMounted(async()=> {
                await this.FetchData();
            })
    }
    async FetchData(){
    /* Function for fetching datas */
        const id = await this.orm.call("sales.report", "create", [{}]);
        this.state.id = id
        this.state.data = await this.orm.call('sales.report','sale_report',[id])
    }
    async ChangeReportType(){
    /* Function for changing report type */
        if (this.ReportRes()) {
            this.ReportRes().innerHTML = this.state.rpt_type;
        }
    }
    async apply_filter(){
    /* Function for applying various filters */
        var filter_data_selected = {};
        if (this.DateFrom() && this.DateFrom().value){
            filter_data_selected.date_from = this.DateFrom().value + ' 00:00:00'
        }
        if (this.DateTo() && this.DateTo().value){
            filter_data_selected.date_to = this.DateTo().value + ' 00:00:00'
        }
        filter_data_selected.report_type = this.state.rpt_type
        await this.orm.call('sales.report', 'write', [this.state.id, filter_data_selected])
        this.state.data = await this.orm.call('sales.report','sale_report',[this.state.id])
    }
    print_pdf(){
    /* Function for Printing pdf */
        this.action.doAction({
            'type': 'ir.actions.report',
            'report_type': 'qweb-pdf',
            'report_name': 'all_in_one_sales_kit.sale_order_report',
            'report_file': 'all_in_one_sales_kit.sale_order_report',
            'data': {
                'report_data': this.state.data
            },
            'context': {
                'active_model': 'sales.report',
                'landscape': 1,
                'sale_order_report': true
            },
            'display_name': 'Sale Order',
        });
    }
    print_xlsx() {
    /* Function for Printing xlsx */
        var self = this;
        var reportData = Object.assign({}, this.state.data, {
            'id': this.state.id,
            'ids': this.state.id ? [this.state.id] : [],
            'doc_ids': this.state.id ? [this.state.id] : [],
        });
        var action = {
            'data': {
                'model': 'sales.report',
                'options': JSON.stringify(reportData),
                'output_format': 'xlsx',
                'report_name': 'Sale Report',
            },
        };
        self.downloadXlsx(action);
    }
    async downloadXlsx(action){
    /* It is to pass data needed to print xlsx report */
        await download({
           url: '/xlsx_reports',
           data: action.data,
       });
    }

}
SaleReport.template = "SaleReport"
registry.category("actions").add('s_r', SaleReport)
