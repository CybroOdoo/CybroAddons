import {registry} from "@web/core/registry";
import {Component, proxy, signal, onWillStart, onMounted, onPatched, onWillUnmount} from "@odoo/owl";

import {useService} from "@web/core/utils/hooks";
import {loadBundle} from "@web/core/assets";
import {_t} from "@web/core/l10n/translation";

// Chart.js mutates the data it receives (adds listeners / internal keys), so
// always give it a plain deep copy rather than the reactive proxy from state.
const plainData = (obj) => JSON.parse(JSON.stringify(obj || {}));

class QualityCoqDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.chartMonthlyTrendRef = signal.ref();
        this.chartCostDistributionRef = signal.ref();
        this.chartProductCoqRef = signal.ref();
        this.chartVendorCoqRef = signal.ref();
        this.chartFailureAnalysisRef = signal.ref();
        this.scrollContainerRef = signal.ref();

        this.charts = {
            monthly: null,
            distribution: null,
            product: null,
            vendor: null,
            failure: null
        };

        this.state = proxy({
            loading: true,
            activeTab: 'overview',
            selectedPeriod: 'This month',
            startDate: null,
            endDate: null,
            selectedProduct: "",
            selectedVendor: "",
            selectedCompany: "",
            products: [],
            vendors: [],
            companies: [],
            data: {
                total_coq: 0.0,
                prevention_cost: 0.0,
                appraisal_cost: 0.0,
                internal_failure_cost: 0.0,
                external_failure_cost: 0.0,
                quality_score: 100.0,
                cost_reduction: 0.0,
                monthly_coq_trend: {},
                cost_distribution: {},
                product_quality_cost: {},
                vendor_cost_comparison: {},
                failure_analysis: {}
            }
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            // Fetch initial filter options
            const filters = await this.orm.call("quality.cost", "get_coq_dashboard_filters", []);
            this.state.products = filters.products;
            this.state.vendors = filters.vendors;
            this.state.companies = filters.companies;
            await this.fetchDashboardData();
        });

        // Owl 3: useEffect no longer takes a dependency array and runs before the
        // DOM exists, so charts are (re)drawn from the mounted/patched hooks instead.
        this.dataVersion = 0;
        this.renderedVersion = -1;
        onMounted(() => this.syncCharts());
        onPatched(() => this.syncCharts());
        onWillUnmount(() => this.destroyCharts());
    }

    syncCharts() {
        if (this.state.loading) {
            // canvases are removed from the DOM while loading
            this.destroyCharts();
            return;
        }
        if (this.renderedVersion !== this.dataVersion) {
            this.renderCharts();
            this.renderedVersion = this.dataVersion;
        }
    }

    selectTab(tab) {
        this.state.activeTab = tab;
        this.scrollToSection(`.section-${tab}`);
    }

    scrollToSection(selector) {
        const container = document.querySelector('.o_dashboard_main_scroll');
        const target = document.querySelector(selector);
        if (container && target) {
            const containerRect = container.getBoundingClientRect();
            const targetRect = target.getBoundingClientRect();
            const relativeTop = targetRect.top - containerRect.top;
            container.scrollTo({
                top: container.scrollTop + relativeTop,
                behavior: 'smooth'
            });
        }
    }

    onFilterChange(ev) {
        const value = ev.target.value;
        this.state.selectedPeriod = value;
        if (value !== 'Custom Date') {
            this.state.startDate = null;
            this.state.endDate = null;
            this.fetchDashboardData();
        }
    }

    onCustomDateSubmit() {
        const start = document.getElementById('start_date').value;
        const end = document.getElementById('end_date').value;
        if (start && end) {
            this.state.startDate = start;
            this.state.endDate = end;
            this.fetchDashboardData();
        }
    }

    onProductFilterChange(ev) {
        this.state.selectedProduct = ev.target.value;
        this.fetchDashboardData();
    }

    onVendorFilterChange(ev) {
        this.state.selectedVendor = ev.target.value;
        this.fetchDashboardData();
    }

    onCompanyFilterChange(ev) {
        this.state.selectedCompany = ev.target.value;
        this.fetchDashboardData();
    }

    async fetchDashboardData() {
        try {
            this.state.loading = true;
            const res = await this.orm.call(
                "quality.cost",
                "get_coq_dashboard_data",
                [],
                {
                    period: this.state.selectedPeriod,
                    start_date: this.state.startDate,
                    end_date: this.state.endDate,
                    product_id: this.state.selectedProduct || false,
                    vendor_id: this.state.selectedVendor || false,
                    company_id: this.state.selectedCompany || false
                }
            );
            if (res) {
                this.state.data = res;
                this.dataVersion++;
            }
        } catch (error) {
            this.notification.add(_t("Could not load the Cost of Quality dashboard data."), {type: "danger"});
        } finally {
            this.state.loading = false;
        }
    }

    renderCharts() {
        this.destroyCharts();

        // 1. Monthly CoQ Trend (Line)
        if (this.chartMonthlyTrendRef()) {
            const data = plainData(this.state.data.monthly_coq_trend);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.tension = 0.4;
                    ds.pointHoverRadius = 6;
                });
            }
            this.charts.monthly = new Chart(this.chartMonthlyTrendRef(), {
                type: 'line',
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom' }
                    },
                    scales: {
                        y: { beginAtZero: true }
                    }
                }
            });
        }

        // 2. Cost Category Distribution (Doughnut)
        if (this.chartCostDistributionRef()) {
            this.charts.distribution = new Chart(this.chartCostDistributionRef(), {
                type: 'doughnut',
                data: plainData(this.state.data.cost_distribution),
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom' }
                    },
                    cutout: '60%'
                }
            });
        }

        // 3. Top Products CoQ (Horizontal Bar)
        if (this.chartProductCoqRef()) {
            const data = plainData(this.state.data.product_quality_cost);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.borderRadius = 6;
                });
            }
            this.charts.product = new Chart(this.chartProductCoqRef(), {
                type: 'bar',
                data: data,
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        x: { beginAtZero: true }
                    }
                }
            });
        }

        // 4. Top Vendors CoQ (Bar)
        if (this.chartVendorCoqRef()) {
            const data = plainData(this.state.data.vendor_cost_comparison);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.borderRadius = 6;
                });
            }
            this.charts.vendor = new Chart(this.chartVendorCoqRef(), {
                type: 'bar',
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        y: { beginAtZero: true }
                    }
                }
            });
        }

        // 5. Failure Analysis by Type (Bar)
        if (this.chartFailureAnalysisRef()) {
            const data = plainData(this.state.data.failure_analysis);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.borderRadius = 6;
                });
            }
            this.charts.failure = new Chart(this.chartFailureAnalysisRef(), {
                type: 'bar',
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        y: { beginAtZero: true }
                    }
                }
            });
        }
    }

    destroyCharts() {
        Object.keys(this.charts).forEach(key => {
            if (this.charts[key]) {
                this.charts[key].destroy();
                this.charts[key] = null;
            }
        });
    }

    openCoQList(type) {
        let resModel = "quality.cost";
        let title = _t("Cost of Quality Reports");
        let domain = [];

        if (type === 'prevention') {
            resModel = "quality.cost.prevention";
            title = _t("Prevention Cost");
        } else if (type === 'appraisal') {
            resModel = "quality.cost.appraisal";
            title = _t("Appraisal Cost");
        } else if (type === 'internal') {
            resModel = "quality.cost.internal.failure";
            title = _t("Internal Failure Cost");
        } else if (type === 'external') {
            resModel = "quality.cost.external.failure";
            title = _t("External Failure Cost");
        }

        this.action.doAction({
            name: title,
            type: "ir.actions.act_window",
            res_model: resModel,
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    async exportExcel() {
        try {
            const res = await this.orm.call(
                "quality.cost",
                "export_coq_excel",
                [],
                {
                    period: this.state.selectedPeriod,
                    start_date: this.state.startDate,
                    end_date: this.state.endDate,
                    product_id: this.state.selectedProduct || false,
                    vendor_id: this.state.selectedVendor || false,
                    company_id: this.state.selectedCompany || false
                }
            );
            if (res && res.file) {
                const bin = atob(res.file);
                const ab = new ArrayBuffer(bin.length);
                const ia = new Uint8Array(ab);
                for (let i = 0; i < bin.length; i++) {
                    ia[i] = bin.charCodeAt(i);
                }
                const blob = new Blob([ab], {type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
                const link = document.createElement('a');
                link.href = window.URL.createObjectURL(blob);
                link.download = res.filename;
                link.click();
            }
        } catch (error) {
            this.notification.add(_t("Could not export the Cost of Quality report to Excel."), {type: "danger"});
        }
    }

    exportPDF() {
        const prodName = this.state.selectedProduct ? this.state.products.find(p => p.id == this.state.selectedProduct)?.display_name : '';
        const vendName = this.state.selectedVendor ? this.state.vendors.find(v => v.id == this.state.selectedVendor)?.display_name : '';
        const todayStr = new Date().toLocaleDateString();

        this.action.doAction({
            type: 'ir.actions.report',
            report_name: 'advanced_quality_management.report_coq_dashboard',
            report_type: 'qweb-pdf',
            data: {
                period: this.state.selectedPeriod,
                start_date: this.state.startDate,
                end_date: this.state.endDate,
                product_id: this.state.selectedProduct || false,
                vendor_id: this.state.selectedVendor || false,
                company_id: this.state.selectedCompany || false,
                product_name: prodName,
                vendor_name: vendName,
                dashboard_data: this.state.data,
                date: todayStr
            }
        });
    }
}

QualityCoqDashboard.template = "advanced_quality_management.QualityCoqDashboard";
registry.category("actions").add("quality_coq_dashboard_tag", QualityCoqDashboard);
