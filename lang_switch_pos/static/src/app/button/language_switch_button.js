import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";

/**
 * Patches ControlButtons to add a button that switches the user's preferred language.
 */
patch(ControlButtons.prototype, {
    /**
     * Click handler of the Change Language button: lists the other active
     * languages and switches to the one the user selects.
     */
    async onClickChangeLanguage() {
        const langIds = await this.env.services.orm.search("res.lang", [["active", "=", true]]);
        if (!langIds.length) {
            return;
        }
        const langs = await this.env.services.orm.read("res.lang", langIds, ["id", "name", "code"]);
        // user.lang is a JS locale (en-US); res.lang codes use an underscore (en_US)
        const currentLang = user.lang.replace("-", "_");
        const availableLangs = langs
            .filter((lang) => lang.code !== currentLang)
            .map((lang) => ({
                id: lang.id,
                label: lang.name,
                item: lang.code,
            }));
        const selectedLang = await makeAwaitable(this.dialog, SelectionPopup, {
            title: _t("Available Languages"),
            list: availableLangs,
        });
        if (selectedLang) {
            await this.switchLanguage(selectedLang);
        }
    },

    /**
     * Saves the selected language on the user and reloads the POS data in it.
     *
     * @param {string} selectedLang - The selected language code.
     */
    async switchLanguage(selectedLang) {
        try {
            await rpc("/web/dataset/call_kw/res.users/language_switch", {
                model: "res.users",
                method: "language_switch",
                args: [user.userId],
                kwargs: { lang: selectedLang },
            });
            await this.pos.reloadData();
        } catch {
            this.dialog.add(AlertDialog, {
                title: _t("Error"),
                body: _t("The language could not be changed. Please try again."),
            });
        }
    },
});
