import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { StudioIcon } from "../icon/studio_icon";
import { NUMERIC_TYPES } from "../utils/field_types";

const OPERATORS = [
    { key: "==", label: _t("is") },
    { key: "!=", label: _t("is not") },
    { key: ">", label: _t("greater than"), numeric: true },
    { key: "<", label: _t("less than"), numeric: true },
    { key: "set", label: _t("is set"), unary: true },
    { key: "unset", label: _t("is not set"), unary: true },
];
const TERM_RE = /^(\w+) (==|!=|>|<) (.+)$/;
const UNSUPPORTED_TYPES = ["one2many", "many2many", "binary", "html", "properties", "json"];

function formatValue(field, value) {
    if (NUMERIC_TYPES.includes(field?.type) || field?.type === "many2one") {
        return String(Number(value) || 0);
    }
    return `'${String(value).replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'`;
}

function parseValue(text) {
    const quoted = /^(['"])(.*)\1$/.exec(text);
    return quoted ? quoted[2].replace(/\\'/g, "'") : text;
}

/** Turn `a == 'x' and not b` into rows, or return null when it is not that simple. */
export function parseCondition(expression) {
    const text = (expression || "").trim();
    if (!text) {
        return { connector: "and", rows: [] };
    }
    const hasAnd = text.includes(" and ");
    const hasOr = text.includes(" or ");
    if (hasAnd && hasOr) {
        return null;
    }
    const connector = hasOr ? "or" : "and";
    const rows = [];
    for (const term of text.split(` ${connector} `)) {
        const trimmed = term.trim();
        const comparison = TERM_RE.exec(trimmed);
        if (comparison) {
            rows.push({ field: comparison[1], operator: comparison[2], value: parseValue(comparison[3]) });
        } else if (/^not \w+$/.test(trimmed)) {
            rows.push({ field: trimmed.slice(4), operator: "unset", value: "" });
        } else if (/^\w+$/.test(trimmed)) {
            rows.push({ field: trimmed, operator: "set", value: "" });
        } else {
            return null;
        }
    }
    return { connector, rows };
}

/**
 * Edits the Python expression of a conditional attribute (invisible,
 * required, readonly) as a list of simple conditions, with the raw expression
 * always available for anything more elaborate.
 */
export class ConditionEditor extends Component {
    static template = "studio_community.ConditionEditor";
    static components = { StudioIcon };
    props = useProps({
        value: t.string(),
        fields: t.object(),
        onChange: t.function(),
    });

    setup() {
        const parsed = parseCondition(this.props.value);
        this.state = proxy({
            isRaw: !parsed,
            connector: parsed?.connector || "and",
            rows: parsed?.rows || [],
            raw: this.props.value,
            isDirty: false,
        });
        if (!this.state.rows.length && !this.state.isRaw) {
            this.addRow();
        }
    }

    getFieldOptions() {
        return Object.values(this.props.fields)
            .filter((field) => !UNSUPPORTED_TYPES.includes(field.type))
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    getOperators(row) {
        const field = this.props.fields[row.field];
        const isNumeric = NUMERIC_TYPES.includes(field?.type);
        if (field?.type === "boolean") {
            return OPERATORS.filter((operator) => operator.unary);
        }
        return OPERATORS.filter((operator) => !operator.numeric || isNumeric);
    }

    isUnary(row) {
        return ["set", "unset"].includes(row.operator);
    }

    getSelection(row) {
        return this.props.fields[row.field]?.selection || null;
    }

    buildExpression() {
        const terms = this.state.rows
            .filter((row) => row.field)
            .map((row) => {
                if (row.operator === "set") {
                    return row.field;
                }
                if (row.operator === "unset") {
                    return `not ${row.field}`;
                }
                return `${row.field} ${row.operator} ${formatValue(this.props.fields[row.field], row.value)}`;
            });
        return terms.join(` ${this.state.connector} `);
    }

    /** Nothing is saved while the condition is being built: it is applied on demand. */
    apply() {
        const expression = this.state.isRaw ? this.state.raw.trim() : this.buildExpression();
        this.state.raw = expression;
        this.state.isDirty = false;
        if (expression && expression !== this.props.value) {
            this.props.onChange(expression);
        }
    }

    addRow() {
        const first = this.getFieldOptions()[0];
        this.state.rows.push({ field: first?.name || "", operator: this.getOperators({ field: first?.name })[0].key, value: "" });
        this.state.isDirty = true;
    }

    removeRow(index) {
        this.state.rows.splice(index, 1);
        this.state.isDirty = true;
    }

    updateRow(row, key, value) {
        row[key] = value;
        if (key === "field") {
            row.operator = this.getOperators(row)[0].key;
            row.value = "";
        }
        this.state.isDirty = true;
    }

    setConnector(connector) {
        this.state.connector = connector;
        this.state.isDirty = true;
    }

    setRaw(raw) {
        this.state.raw = raw;
        this.state.isDirty = true;
    }

    toggleRaw() {
        if (this.state.isRaw) {
            const parsed = parseCondition(this.state.raw);
            if (!parsed) {
                return;
            }
            this.state.connector = parsed.connector;
            this.state.rows = parsed.rows;
        } else {
            this.state.raw = this.buildExpression();
        }
        this.state.isRaw = !this.state.isRaw;
    }

    canLeaveRaw() {
        return Boolean(parseCondition(this.state.raw));
    }
}
