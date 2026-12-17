/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';
import { rpc } from "@web/core/network/rpc";

export class PortalDashBoardGraph extends Interaction {
    static selector = '.o_portal_dashboard';

     start() {
        var self = this;
        this.fetch_data();
    }
    fetch_data() {
        var self = this;
        rpc('/portal/dashboard/data', {}).then(function (result) {
            // Sales Chart
            if (document.getElementById('sales_pie')) {
                new Chart(document.getElementById('sales_pie'), {
                    type: 'doughnut',
                    data: {
                        labels: ['Sale Orders', 'Quotations'],
                        datasets: [{
                            data: result.target,
                            backgroundColor: ['#28a745', '#17a2b8'], // Green, Info
                            borderWidth: 0,
                            hoverOffset: 4
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' },
                            title: { display: false }
                        },
                        cutout: '70%',
                    }
                });
            }

            // Purchase Chart
            if (document.getElementById('purchase_pie')) {
                new Chart(document.getElementById('purchase_pie'), {
                    type: 'doughnut',
                    data: {
                        labels: ['Purchase Orders', 'RFQs'],
                        datasets: [{
                            data: result.target_po,
                            backgroundColor: ['#6c757d', '#ffc107'], // Gray, Warning
                            borderWidth: 0,
                            hoverOffset: 4
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' },
                            title: { display: false }
                        },
                        cutout: '70%',
                    }
                });
            }

            // Accounting Chart
            if (document.getElementById('account_pie')) {
                new Chart(document.getElementById('account_pie'), {
                    type: 'doughnut',
                    data: {
                        labels: ['Invoices', 'Bills'],
                        datasets: [{
                            data: result.target_accounting,
                            backgroundColor: ['#007bff', '#dc3545'], // Primary, Danger
                            borderWidth: 0,
                            hoverOffset: 4
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' },
                            title: { display: false }
                        },
                        cutout: '70%',
                    }
                });
            }
        });
    }
}
registry
    .category('public.interactions')
    .add('all_in_one_website_kit.portal_dashboard_graph', PortalDashBoardGraph);

