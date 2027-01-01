/** @odoo-module **/
import { proxy } from "@odoo/owl";


export const followerState = proxy({
    checked: {},
    version: 0,

    isChecked(followerId) {
        return this.checked[followerId] !== false;
    },

    toggle(followerId, value) {
        this.checked[followerId] = value;
        this.version++;
    }
});
