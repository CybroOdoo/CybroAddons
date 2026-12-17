/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { rpc } from "@web/core/network/rpc";
import { registry } from '@web/core/registry';

/** Extends the public widget class to add the events
*/
export class CallPrice extends Interaction {
    static selector = '#call_for_price';
    dynamicContent = {
        '#send_btn': { 't-on-click': this._onClickActionSend },
    };

    _onClickActionSend() {
        var first = document.querySelector('#first_name').value;
        var last = document.querySelector('#last_name').value;
        var product_id = document.querySelector('#product_id').value;
        var phone = document.querySelector('#phone').value;
        var email = document.querySelector('#email').value;
        var message = document.querySelector('#message').value;
        var qty = document.querySelector('#quantity').value;
        if (first && last && product_id && phone && email && message && qty) {
            this.el.style.display = 'none';
            var self = this;
            rpc("/web/dataset/call_kw/call.price/create_form", {
                model: 'call.price',
                method: 'create_form',
                args: [],
                kwargs: {
                    first: first,
                    last: last,
                    product_id: product_id,
                    phone: phone,
                    email: email,
                    message: message,
                    qty: qty
                }
            }).then(function (result) {
                document.getElementById('alert_message').style.display = "block"
            });
        } else {
            alert("please fill the required fields");
        }
    }
}

registry
    .category('public.interactions')
    .add('all_in_one_website_kit.create_call_price.js', CallPrice);
