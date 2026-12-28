/** @odoo-module **/

const DEFAULT_THEME_COLORS = {
    primary: "#800D37",
    primaryDark: "#5B0626",
    primarySoft: "#9E1A4C",
    primaryRgb: "128, 13, 55",
    secondary: "#475569",
    secondaryDark: "#334155",
};

/**
 * Return the active Textile ERP theme colors from CSS variables, falling back
 * to the default Ruby Burgundy & Industrial Steel Slate palette if variables are unavailable.
 */
export function getTextileThemeColors() {
    if (typeof document === "undefined" || !document.documentElement) {
        return { ...DEFAULT_THEME_COLORS };
    }
    const styles = getComputedStyle(document.documentElement);
    const read = (varName, fallback) => styles.getPropertyValue(varName).trim() || fallback;
    return {
        primary: read("--o-textile-primary", DEFAULT_THEME_COLORS.primary),
        primaryDark: read("--o-textile-primary-dark", DEFAULT_THEME_COLORS.primaryDark),
        primarySoft: read("--o-textile-primary-soft", DEFAULT_THEME_COLORS.primarySoft),
        primaryRgb: read("--o-textile-primary-rgb", DEFAULT_THEME_COLORS.primaryRgb),
        secondary: read("--o-textile-secondary", DEFAULT_THEME_COLORS.secondary),
        secondaryDark: read("--o-textile-secondary-dark", DEFAULT_THEME_COLORS.secondaryDark),
    };
}

