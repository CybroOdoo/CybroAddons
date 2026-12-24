import { Component, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { getColor, hexToRGBA } from "@web/core/colors/colors";
import { useChart } from "@web/core/utils/chart_hook";

/** Requests per day as stacked areas, one per feature. */
export class DashboardChart extends Component {
    static template = "ai_kit_community.DashboardChart";

    props = useProps({ labels: t.array(), datasets: t.array() });

    chart = useChart(() => this.getChartConfig());

    getChartConfig() {
        const colorScheme = cookie.get("color_scheme");
        const count = this.props.datasets.length;
        return {
            type: "line",
            data: {
                labels: this.props.labels,
                datasets: this.props.datasets.map((dataset, index) => {
                    // Some palettes carry an alpha channel; keep the six colour digits.
                    const color = getColor(index, colorScheme, count).slice(0, 7);
                    return {
                        label: dataset.label,
                        data: dataset.data,
                        borderColor: color,
                        backgroundColor: hexToRGBA(color, 0.18),
                        borderWidth: 2,
                        fill: true,
                        tension: 0.4,
                        pointRadius: 0,
                        pointHoverRadius: 5,
                    };
                }),
            },
            options: {
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "top", align: "end", labels: { usePointStyle: true, boxHeight: 6 } },
                },
                scales: {
                    x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
                    y: { stacked: true, beginAtZero: true, border: { display: false }, ticks: { precision: 0 } },
                },
            },
        };
    }
}
