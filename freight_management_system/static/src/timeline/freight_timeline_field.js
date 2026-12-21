import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const STEPS = [
    { stage: "booked", label: _t("Booked"), date: "freight_date_booked" },
    { stage: "confirmed", label: _t("Carrier confirmed"), date: "freight_date_confirmed" },
    { stage: "picked_up", label: _t("Picked up"), date: "freight_date_picked_up" },
    { stage: "in_transit", label: _t("In transit"), date: "freight_date_in_transit" },
    { stage: "out_for_delivery", label: _t("Out for delivery"), date: "freight_date_out_for_delivery" },
    { stage: "delivered", label: _t("Delivered"), date: "date_done" },
];
const ORDER = ["draft", "quoting", ...STEPS.map((s) => s.stage)];

/**
 * Vertical milestone timeline for a shipment (wireframe 1k).
 */
export class FreightTimelineField extends Component {
    static template = "freight_management_system.TimelineField";
    props = useProps({ ...standardFieldProps });

    get steps() {
        const data = this.props.record.data;
        const reached = ORDER.indexOf(data[this.props.name]);
        return STEPS.map((step) => {
            const index = ORDER.indexOf(step.stage);
            const date = data[step.date];
            return {
                ...step,
                done: index <= reached,
                current: index === reached && step.stage !== "delivered",
                dateLabel: date ? formatDateTime(date) : "",
            };
        });
    }

    get isLate() {
        return this.props.record.data.freight_is_late;
    }

    get notBooked() {
        return ["draft", "quoting"].includes(this.props.record.data[this.props.name]);
    }
}

export const freightTimelineField = {
    component: FreightTimelineField,
    displayName: _t("Freight Timeline"),
    supportedTypes: ["selection"],
    fieldDependencies: [
        ...STEPS.map((s) => ({ name: s.date, type: "datetime" })),
        { name: "freight_is_late", type: "boolean" },
    ],
};

registry.category("fields").add("freight_timeline", freightTimelineField);
