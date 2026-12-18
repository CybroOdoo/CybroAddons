/** @odoo-module **/

import { registry } from "@web/core/registry";

/*
 * "Quick Access" is its own app (so it gets a tile in the app switcher and
 * can be a role's landing screen) but its root menu deliberately has no
 * children - every shortcut lives inside the component. With the
 * medico_hospital_theme sidebar installed that would leave the rail empty on this
 * screen, so tell the theme to show the HMS app's menus there instead.
 *
 * The registry category is created on demand and only ever read by
 * medico_hospital_theme; without that theme installed this registration is inert,
 * so there's no dependency on it.
 */
registry
    .category("medico_hospital_theme.sidebar_menu_source")
    .add("medico_hospital_management.menu_quick_access_root", "medico_hospital_management.menu_hospital_root");
