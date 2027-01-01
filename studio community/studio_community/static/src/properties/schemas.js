import { _t } from "@web/core/l10n/translation";
import { NUMERIC_TYPES, WIDGETS } from "../utils/field_types";

/**
 * Describes the properties offered for each element. A descriptor is
 * `{ attr, label, type, ... }` where `type` is one of:
 *  - text, number, code: free input stored as is;
 *  - toggle: `on`/`off` are the attribute values of each state (null removes
 *    the attribute, which is how a default is expressed);
 *  - select: `options` is a list of `[value, label]`;
 *  - field: a field of the model, restricted to `fieldTypes`;
 *  - condition: never, always or a condition on the record;
 *  - groups: user groups allowed to see the element.
 */

const flag = (attr, label, help) => ({ attr, label, help, type: "toggle", on: "1", off: null });
const permission = (attr, label) => ({ attr, label, type: "toggle", on: null, off: "0" });
const DATE_TYPES = ["date", "datetime"];

const VISIBILITY = [
    { attr: "invisible", label: _t("Hidden"), type: "condition" },
    { attr: "groups", label: _t("Visible to"), type: "groups" },
];

const VIEW_SCHEMAS = {
    form: () => [
        permission("create", _t("Can create")),
        permission("edit", _t("Can edit")),
        permission("delete", _t("Can delete")),
        permission("duplicate", _t("Can duplicate")),
    ],
    list: () => [
        {
            attr: "editable",
            label: _t("Edit in the list"),
            type: "select",
            options: [
                ["", _t("No, open the form")],
                ["bottom", _t("Yes, new lines at the bottom")],
                ["top", _t("Yes, new lines at the top")],
            ],
        },
        { attr: "default_order", label: _t("Default sort"), type: "text", placeholder: "create_date desc" },
        { attr: "limit", label: _t("Records per page"), type: "number", placeholder: "80" },
        permission("create", _t("Can create")),
        permission("edit", _t("Can edit")),
        permission("delete", _t("Can delete")),
        flag("multi_edit", _t("Edit several records at once")),
        { attr: "decoration-danger", label: _t("Red when"), type: "code", placeholder: "x_stage == 'late'" },
        { attr: "decoration-warning", label: _t("Orange when"), type: "code" },
        { attr: "decoration-success", label: _t("Green when"), type: "code" },
        { attr: "decoration-muted", label: _t("Grey when"), type: "code" },
    ],
    kanban: () => [
        { attr: "default_group_by", label: _t("Group columns by"), type: "field", groupable: true },
        { attr: "default_order", label: _t("Default sort"), type: "text", placeholder: "create_date desc" },
        { attr: "highlight_color", label: _t("Card colour"), type: "field", fieldTypes: ["integer"] },
        permission("create", _t("Can create")),
        permission("quick_create", _t("Quick create in a column")),
    ],
    search: () => [],
    calendar: () => [
        { attr: "date_start", label: _t("Start date"), type: "field", fieldTypes: DATE_TYPES, required: true },
        { attr: "date_stop", label: _t("End date"), type: "field", fieldTypes: DATE_TYPES },
        { attr: "color", label: _t("Colour by"), type: "field", fieldTypes: ["many2one", "selection"] },
        {
            attr: "mode",
            label: _t("Default scale"),
            type: "select",
            options: [
                ["", _t("Week")],
                ["day", _t("Day")],
                ["month", _t("Month")],
                ["year", _t("Year")],
            ],
        },
        permission("quick_create", _t("Quick create")),
    ],
    pivot: () => [
        flag("disable_linking", _t("Cells do not open records")),
        flag("display_quantity", _t("Show the record count")),
    ],
    graph: () => [
        {
            attr: "type",
            label: _t("Chart"),
            type: "select",
            options: [
                ["", _t("Bar")],
                ["line", _t("Line")],
                ["pie", _t("Pie")],
            ],
        },
        { attr: "stacked", label: _t("Stacked"), type: "toggle", on: null, off: "0" },
        {
            attr: "order",
            label: _t("Sort"),
            type: "select",
            options: [
                ["", _t("None")],
                ["asc", _t("Ascending")],
                ["desc", _t("Descending")],
            ],
        },
    ],
};

function getWidgetDescriptor(field) {
    const widgets = WIDGETS[field?.type] || [];
    if (!widgets.length) {
        return [];
    }
    return [
        {
            attr: "widget",
            label: _t("Display as"),
            type: "select",
            options: [["", _t("Default")], ...widgets.map((widget) => [widget, widget])],
        },
    ];
}

function getFieldSchema(viewType, field) {
    const widget = getWidgetDescriptor(field);
    if (viewType === "form") {
        return [
            ...widget,
            ...(["char", "text", "integer", "float", "many2one"].includes(field?.type)
                ? [{ attr: "placeholder", label: _t("Placeholder"), type: "text" }]
                : []),
            { attr: "required", label: _t("Required"), type: "condition" },
            { attr: "readonly", label: _t("Read only"), type: "condition" },
            ...VISIBILITY,
        ];
    }
    if (viewType === "list") {
        return [
            ...widget,
            {
                attr: "optional",
                label: _t("Optional column"),
                type: "select",
                options: [
                    ["", _t("Always shown")],
                    ["show", _t("Optional, shown by default")],
                    ["hide", _t("Optional, hidden by default")],
                ],
            },
            ...(NUMERIC_TYPES.includes(field?.type)
                ? [{ attr: "sum", label: _t("Show the total"), type: "toggle", on: _t("Total"), off: null }]
                : []),
            flag("column_invisible", _t("Hide the column")),
            { attr: "required", label: _t("Required"), type: "condition" },
            { attr: "readonly", label: _t("Read only"), type: "condition" },
            { attr: "groups", label: _t("Visible to"), type: "groups" },
        ];
    }
    if (viewType === "kanban") {
        return [...widget, ...VISIBILITY];
    }
    if (viewType === "pivot" || viewType === "graph") {
        return [
            {
                attr: "type",
                label: _t("Used as"),
                type: "select",
                options: [
                    ["row", _t("Row")],
                    ...(viewType === "pivot" ? [["col", _t("Column")]] : []),
                    ["measure", _t("Measure")],
                ],
            },
            ...(DATE_TYPES.includes(field?.type)
                ? [
                      {
                          attr: "interval",
                          label: _t("Grouped by"),
                          type: "select",
                          options: [
                              ["", _t("Month")],
                              ["day", _t("Day")],
                              ["week", _t("Week")],
                              ["quarter", _t("Quarter")],
                              ["year", _t("Year")],
                          ],
                      },
                  ]
                : []),
        ];
    }
    return [];
}

const ELEMENT_SCHEMAS = {
    group: () => [{ attr: "string", label: _t("Title"), type: "text" }, ...VISIBILITY],
    page: () => [{ attr: "string", label: _t("Title"), type: "text" }, ...VISIBILITY],
    notebook: () => [],
    separator: () => [{ attr: "string", label: _t("Title"), type: "text" }],
    label: () => [{ attr: "string", label: _t("Text"), type: "text" }],
    button: () => [
        { attr: "string", label: _t("Label"), type: "text" },
        {
            attr: "class",
            label: _t("Style"),
            type: "select",
            options: [
                ["", _t("Default")],
                ["btn-primary", _t("Primary")],
                ["btn-secondary", _t("Secondary")],
            ],
        },
        ...VISIBILITY,
    ],
    filter: (isGroupBy) => [
        { attr: "string", label: _t("Label"), type: "text" },
        ...(isGroupBy ? [] : [{ attr: "domain", label: _t("Records matching"), type: "code", placeholder: "[('active', '=', True)]" }]),
        ...VISIBILITY,
    ],
};

export const ELEMENT_NAMES = {
    group: _t("Group"),
    page: _t("Tab"),
    notebook: _t("Tabs"),
    separator: _t("Separator"),
    label: _t("Text"),
    button: _t("Button"),
    filter: _t("Filter"),
    field: _t("Field"),
};

export function getViewSchema(viewType) {
    return VIEW_SCHEMAS[viewType]?.() || [];
}

export function getElementSchema(viewType, node, field, isGroupBy) {
    if (node.tag === "field") {
        return getFieldSchema(viewType, field);
    }
    return ELEMENT_SCHEMAS[node.tag]?.(isGroupBy) || [];
}
