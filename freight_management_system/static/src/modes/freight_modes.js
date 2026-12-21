import { _t } from "@web/core/l10n/translation";

/**
 * What a transport mode calls its tracking number.
 * Mirrors FREIGHT_MODE_INFO in models/stock_picking.py (portal pages use that one).
 */
export const MODE_INFO = {
    ftl: {
        ref: _t("PRO number"),
        refHint: _t("The carrier's freight bill number, printed on the delivery receipt"),
    },
    ltl: {
        ref: _t("PRO number"),
        refHint: _t("The carrier's freight bill number, printed on the delivery receipt"),
    },
    ocean: {
        ref: _t("Bill of Lading no."),
        refHint: _t("The shipping line's B/L number; it also tracks the container"),
    },
    air: {
        ref: _t("Air Waybill no."),
        refHint: _t("The airline's 11-digit AWB number"),
    },
    rail: {
        ref: _t("Rail waybill no."),
        refHint: _t("The railroad's waybill number"),
    },
    intermodal: {
        ref: _t("Bill of Lading no."),
        refHint: _t("The carrier's B/L number for the whole door-to-door move"),
    },
    last_mile: {
        ref: _t("Tracking no."),
        refHint: _t("The courier's tracking number"),
    },
};

export function modeInfo(mode) {
    return MODE_INFO[mode] || MODE_INFO.ftl;
}
