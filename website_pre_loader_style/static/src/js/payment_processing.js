/** ***************************************************************************
 *
 *    Cybrosys Technologies Pvt. Ltd.
 *
 *    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
 *    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
 *
 *    You can modify it under the terms of the GNU AFFERO
 *    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
 *
 *    This program is distributed in the hope that it will be useful,
 *    but WITHOUT ANY WARRANTY; without even the implied warranty of
 *    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
 *
 *    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
 *    (AGPL v3) along with this program.
 *    If not, see <http://www.gnu.org/licenses/>.
 *
 *************************************************************************** */
/**
 * Payment Status Interaction patch (Odoo 20).
 * Patches the core PaymentStatus Interaction to block the UI while
 * the payment is being processed.
 */
import { PaymentStatus } from "@payment/interactions/payment_status";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(PaymentStatus.prototype, {
    /**
     * Override start() to display a blocking UI overlay while the payment is processed.
     */
    start() {
        if (this.services && this.services.ui) {
            this.services.ui.block({
                message: _t("We are processing your payment. Please wait."),
            });
        }
        return super.start(...arguments);
    },
});
