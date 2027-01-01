import { _t } from "@web/core/l10n/translation";

/**
 * Field kinds offered by the palette. `type` is the ORM type; `widget` and
 * `selection` are presets; `needsSetup` opens the field dialog before creating.
 */
export const FIELD_KINDS = [
    { key: "char", type: "char", label: _t("Text"), icon: "text" },
    { key: "text", type: "text", label: _t("Multiline"), icon: "lines" },
    { key: "html", type: "html", label: _t("Rich text"), icon: "code" },
    { key: "integer", type: "integer", label: _t("Integer"), icon: "number" },
    { key: "float", type: "float", label: _t("Decimal"), icon: "decimal" },
    { key: "monetary", type: "monetary", label: _t("Monetary"), icon: "money" },
    { key: "boolean", type: "boolean", label: _t("Checkbox"), icon: "checkbox" },
    { key: "date", type: "date", label: _t("Date"), icon: "calendar" },
    { key: "datetime", type: "datetime", label: _t("Date & time"), icon: "clock" },
    { key: "selection", type: "selection", label: _t("Selection"), icon: "list", needsSetup: true },
    {
        key: "priority",
        type: "selection",
        label: _t("Priority"),
        icon: "star",
        widget: "priority",
        selection: [
            ["0", _t("Normal")],
            ["1", _t("High")],
            ["2", _t("Very high")],
        ],
    },
    { key: "many2one", type: "many2one", label: _t("Many2one"), icon: "link", needsSetup: true },
    { key: "one2many", type: "one2many", label: _t("One2many"), icon: "one2many", needsSetup: true },
    { key: "many2many", type: "many2many", label: _t("Many2many"), icon: "many2many", needsSetup: true },
    {
        key: "tags",
        type: "many2many",
        label: _t("Tags"),
        icon: "tag",
        widget: "many2many_tags",
        needsSetup: true,
    },
    { key: "binary", type: "binary", label: _t("File"), icon: "file" },
    { key: "image", type: "binary", label: _t("Image"), icon: "image", widget: "image" },
    { key: "related", type: "related", label: _t("Related"), icon: "external", needsSetup: true },
];

const TYPE_ICONS = {
    char: "text",
    text: "lines",
    html: "code",
    integer: "number",
    float: "decimal",
    monetary: "money",
    boolean: "checkbox",
    date: "calendar",
    datetime: "clock",
    selection: "list",
    many2one: "link",
    one2many: "one2many",
    many2many: "many2many",
    binary: "file",
    image: "image",
    reference: "link",
    json: "code",
    properties: "settings",
};

export function getFieldIcon(type) {
    return TYPE_ICONS[type] || "field";
}

/** Widgets offered for each field type; the empty entry is the default. */
export const WIDGETS = {
    char: ["email", "phone", "url", "badge", "CopyClipboardChar"],
    integer: ["progressbar", "handle", "color_picker"],
    float: ["percentage", "float_time", "progressbar"],
    boolean: ["boolean_toggle", "boolean_favorite"],
    selection: ["radio", "badge", "priority", "statusbar"],
    many2one: ["many2one_avatar", "selection", "radio"],
    many2many: ["many2many_tags", "many2many_checkboxes"],
    binary: ["image", "pdf_viewer"],
};

export const NUMERIC_TYPES = ["integer", "float", "monetary"];

export const VIEW_TYPES = [
    { type: "form", label: _t("Form"), icon: "form" },
    { type: "list", label: _t("List"), icon: "table" },
    { type: "kanban", label: _t("Kanban"), icon: "kanban" },
    { type: "search", label: _t("Search"), icon: "search" },
    { type: "calendar", label: _t("Calendar"), icon: "calendar" },
    { type: "pivot", label: _t("Pivot"), icon: "pivot" },
    { type: "graph", label: _t("Graph"), icon: "graph" },
];
