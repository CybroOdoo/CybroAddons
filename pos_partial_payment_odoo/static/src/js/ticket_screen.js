import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { fuzzyLookup } from "@web/core/utils/search";

patch(TicketScreen.prototype, {
    _getFilterOptions() {
        const orderStates = super._getFilterOptions();
        orderStates.set("PARTIAL", { text: _t("Partial") });
        return orderStates;
    },

    async _updateSyncedOrders() {
        if (this.state.filter !== "PARTIAL") {
            return await super._updateSyncedOrders(...arguments);
        }
        const screenState = this.pos.screenState.ticketScreen;
        const domain = this._computeSyncedOrdersDomain();
        const offset = screenState.offsetByDomain[JSON.stringify(domain)] || 0;
        const config_id = this.pos.config.id;
        const { orders, totalCount } = await this.pos.data.call(
            "pos.order",
            "search_partial_order_ids",
            [],
            {
                config_id,
                domain,
                limit: this.state.nbrByPage,
                offset,
            }
        );

        if (!screenState.offsetByDomain[JSON.stringify(domain)]) {
            screenState.offsetByDomain[JSON.stringify(domain)] = 0;
        }
        screenState.offsetByDomain[JSON.stringify(domain)] += (orders || []).length;
        screenState.totalCount = totalCount || 0;

        const idsToFetch = (orders || []).map((info) => info[0]);
        if (idsToFetch.length > 0) {
            await this.pos.data.loadServerOrders([["id", "in", idsToFetch]]);
        }
    },

    get isOrderSynced() {
        const order = this.getSelectedOrder();
        if (this.state.filter === "PARTIAL" && order && this.isOrderDoneOrPaid(order)) {
            return true;
        }
        return super.isOrderSynced;
    },

    getFilteredOrderList() {
        if (this.state.filter !== "PARTIAL") {
            return super.getFilteredOrderList();
        }
        const orderModel = this.pos.models["pos.order"];
        let orders = orderModel.filter(
            (o) =>
                o.is_partial_payment &&
                this.isOrderDoneOrPaid(o) &&
                !this.isOrderCancelled(o)
        );

        if (this.state.search.searchTerm) {
            const repr = this._getSearchFields()[this.state.search.fieldName].repr;
            orders = fuzzyLookup(this.state.search.searchTerm, orders, repr);
        }
        if (this.state.search.partnerId && this.state.search.fieldName === "PARTNER") {
            orders = orders.filter((order) => order.partner_id?.id === this.state.search.partnerId);
        }
        if (this.state.selectedPreset) {
            orders = orders.filter((order) => order.preset_id?.id === this.state.selectedPreset.id);
        }

        orders.sort((a, b) => {
            if (!a.date_order.equals(b.date_order)) {
                return b.date_order - a.date_order;
            }
            const nameA = parseInt(a.pos_reference.replace(/\D/g, "")) || 0;
            const nameB = parseInt(b.pos_reference.replace(/\D/g, "")) || 0;
            return nameB - nameA;
        });

        return orders.slice(
            (this.state.page - 1) * this.state.nbrByPage,
            this.state.page * this.state.nbrByPage
        );
    },

    getStatus(order) {
        if (
            this.state.filter === "PARTIAL" &&
            this.isOrderDoneOrPaid(order) &&
            !this.isOrderCancelled(order)
        ) {
            return _t("Paid");
        }
        return super.getStatus(order);
    },

    shouldHideDeleteButton(order) {
        if (this.state.filter === "PARTIAL") {
            return true;
        }
        return super.shouldHideDeleteButton(order);
    },
});
