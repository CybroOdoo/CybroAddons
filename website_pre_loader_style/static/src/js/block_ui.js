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
import { BlockUI } from "@web/core/ui/block_ui";
import { patch } from "@web/core/utils/patch";
import { proxy } from "@odoo/owl";

/**
 * Customization of BlockUI setup method to handle the loading spinner and style.
 */
patch(BlockUI.prototype, {
    /**
     * Custom setup method.
     */
    setup() {
        super.setup(...arguments);
        this.spin_state = proxy({
            enabled: true,
            loader_style: "dual",
        });
        fetch("/website_pre_loader_style/loader_config")
            .then((response) => (response.ok ? response.json() : null))
            .then((result) => {
                if (result) {
                    this.spin_state.enabled = Boolean(result.enabled);
                    this.spin_state.loader_style = result.loader_style || "dual";
                }
            })
            .catch(() => {});
    },
});
