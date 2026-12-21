import { registry } from "@web/core/registry";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { ListRenderer } from "@web/views/list/list_renderer";

/**
 * The carrier quotes of a shipment, grouped under a header row for what they cover: the whole
 * shipment, then each leg, with its transport mode. Only for understanding the list: the headers
 * are not records and follow the quotes (they need the quotes to be sorted by section).
 */
export class FreightQuoteListRenderer extends ListRenderer {
    static rowsTemplate = "freight_management_system.QuoteRows";

    /** The header above this quote, when its section is not the one of the quote before. */
    quoteSection(record, index) {
        const title = record.data.freight_section;
        if (!title) {
            return null;
        }
        const previous = this.props.list.records[index - 1];
        if (previous && previous.data.freight_section === title) {
            return null;
        }
        const count = this.props.list.records.filter((r) => r.data.freight_section === title).length;
        return { title, mode: record.data.freight_section_mode, count };
    }
}

export class FreightQuoteOne2Many extends X2ManyField {
    static components = { ...X2ManyField.components, ListRenderer: FreightQuoteListRenderer };
}

export const freightQuoteOne2Many = {
    ...x2ManyField,
    component: FreightQuoteOne2Many,
};

registry.category("fields").add("freight_quote_one2many", freightQuoteOne2Many);
