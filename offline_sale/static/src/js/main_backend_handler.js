import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";

const serviceRegistry = registry.category("services");
/**
 * Service responsible for preloading and caching Offline Sales data.
 */

const offlineHandler = {
    async start(env) {
        // Pre-load offline data in the background after Odoo boots
        async function syncOfflineData() {
            try {
                const data = await rpc("/web/dataset/call_kw/sale.order/get_offline_data", {
                    model: "sale.order",
                    method: "get_offline_data",
                    args: [],
                    kwargs: {},
                });
                if (data && data.products) {
                    localStorage["offline_sale_db_data"] = JSON.stringify(data);
                }
            } catch {
                // The terminal loads its data again when it is opened
            }
        }

        // Delay sync so it doesn't slow down Odoo boot
        setTimeout(syncOfflineData, 5000);
    }
};

serviceRegistry.add("offline_sale.main_handler", offlineHandler);
