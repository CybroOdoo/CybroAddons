import {registry} from "@web/core/registry";
import {Component, proxy, signal, onWillStart, onMounted, onPatched, onWillUnmount} from "@odoo/owl";

import {useService} from "@web/core/utils/hooks";
import {loadBundle} from "@web/core/assets";
import {_t} from "@web/core/l10n/translation";

// Chart.js mutates the data it receives (adds listeners / internal keys), so
// always give it a plain deep copy rather than the reactive proxy from state.
const plainData = (obj) => JSON.parse(JSON.stringify(obj || {}));

class QualityDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.chartPassFailRef = signal.ref();
        this.chartMonthlyTrendRef = signal.ref();
        this.chartTeamPerformanceRef = signal.ref();
        this.chartProductDefectsRef = signal.ref();
        this.scrollContainerRef = signal.ref();

        this.charts = {
            passFail: null,
            monthly: null,
            team: null,
            product: null
        };

        this.state = proxy({
            loading: true,
            activeTab: 'overview',
            selectedPeriod: 'This month',
            startDate: null,
            endDate: null,
            data: {
                total_checks: 0,
                passed_checks: 0,
                failed_checks: 0,
                pass_rate: 0,
                open_alerts: 0,
                pass_fail_chart: {},
                monthly_trend: {},
                team_performance: {},
                product_defects: {}
            }
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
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

    openQCList(filterType) {
        let domain = [];
        if (filterType === 'pass') {
            domain = [['result', '=', 'pass']];
        } else if (filterType === 'fail') {
            domain = [['result', '=', 'fail']];
        }
        this.action.doAction({
            name: _t("Quality Checks"),
            type: "ir.actions.act_window",
            res_model: "quality.check",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    openAlertsList() {
        this.action.doAction({
            name: _t("Quality Alerts"),
            type: "ir.actions.act_window",
            res_model: "quality.alert",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: [['state', '!=', 'closed']],
            target: "current",
        });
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
    async fetchDashboardData() {
        try {
            this.state.loading = true;
            const res = await this.orm.call(
                "quality.check",
                "get_dashboard_data",
                [],
                {
                    value: this.state.selectedPeriod,
                    start_date: this.state.startDate,
                    end_date: this.state.endDate
                }
            );
            if (res) {
                this.state.data = res;
                this.dataVersion++;
            }
        } catch (error) {
            this.notification.add(_t("Could not load the quality dashboard data."), {type: "danger"});
        } finally {
            this.state.loading = false;
        }
    }

    renderCharts() {
        this.destroyCharts();

        // 1. Pass vs Fail Analysis (Pie)
        if (this.chartPassFailRef()) {
            this.charts.passFail = new Chart(this.chartPassFailRef(), {
                type: 'doughnut', /* Custom Doughnut style */
                data: plainData(this.state.data.pass_fail_chart),
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom' }
                    },
                    cutout: '65%' /* Hollow center */
                }
            });
        }

        // 2. Monthly Inspection Trend (Line)
        if (this.chartMonthlyTrendRef()) {
            const data = plainData(this.state.data.monthly_trend);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.tension = 0.4; /* Smooth bezier curves */
                    ds.pointBackgroundColor = '#7c4dff';
                    ds.pointBorderColor = '#fff';
                    ds.pointHoverRadius = 7;
                });
            }
            this.charts.monthly = new Chart(this.chartMonthlyTrendRef(), {
                type: 'line',
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        y: { beginAtZero: true, ticks: { stepSize: 1 } }
                    }
                }
            });
        }

        // 3. Team Performance Analysis (Bar)
        if (this.chartTeamPerformanceRef()) {
            const data = plainData(this.state.data.team_performance);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.borderRadius = 6; /* Rounded bars */
                });
            }
            this.charts.team = new Chart(this.chartTeamPerformanceRef(), {
                type: 'bar',
                data: data,
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom' }
                    },
                    scales: {
                        y: { beginAtZero: true, ticks: { stepSize: 1 } }
                    }
                }
            });
        }

        // 4. Product Defect Analysis (Horizontal Bar)
        if (this.chartProductDefectsRef()) {
            const data = plainData(this.state.data.product_defects);
            if (data && data.datasets) {
                data.datasets.forEach(ds => {
                    ds.borderRadius = 6; /* Rounded horizontal bars */
                });
            }
            this.charts.product = new Chart(this.chartProductDefectsRef(), {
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
                        x: { beginAtZero: true, ticks: { stepSize: 1 } }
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
}

QualityDashboard.template = "advanced_quality_management.QualityDashboard";
registry.category("actions").add("quality_dashboard_tag", QualityDashboard);
