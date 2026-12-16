import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { formatMonetary } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/**
 * Review > Review Overview: one card per list of the Review menu (To
 * Review and Health Checks) with its count and amount, as of now. A card
 * opens its list; the server (account.review) gives the cards and the
 * actions, so they follow the same rules as the menus.
 */
export class ReviewOverview extends Component {
    static template = "base_accounting_kit.ReviewOverview";
    static components = { ControlPanel };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({ data: null, loading: false });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("account.review", "get_overview", []);
        this.state.loading = false;
    }

    sections() {
        const sections = [];
        for (const card of this.state.data?.cards || []) {
            let section = sections.find((s) => s.key === card.section);
            if (!section) {
                section = { key: card.section, name: card.section_name, cards: [] };
                sections.push(section);
            }
            section.cards.push(card);
        }
        return sections;
    }

    amount(card) {
        return formatMonetary(card.amount, { currencyId: this.state.data.currency_id });
    }

    async open(card) {
        const action = await this.orm.call("account.review", "action_open_check", [card.key]);
        await this.actionService.doAction(action);
    }
}

registry.category("actions").add("kit_review_overview", ReviewOverview);
