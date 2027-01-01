import { describe, expect, test } from "@odoo/hoot";
import { parseCondition } from "@studio_community/properties/condition_editor";
import {
    findAll,
    findNode,
    getGroupByField,
    getNodeLabel,
    getParentPath,
    isAlwaysInvisible,
    parseArch,
} from "@studio_community/utils/arch";

describe.current.tags("headless");

const ARCH = `
    <form>
        <sheet>
            <group name="main">
                <field name="name"/>
                <field name="email" string="E-mail" invisible="1"/>
            </group>
            <group>
                <field name="phone"/>
            </group>
        </sheet>
    </form>`;

test("paths locate nodes by position among siblings of the same tag", () => {
    const tree = parseArch(ARCH);
    expect(tree.path).toBe("/form");
    const fields = findAll(tree, (node) => node.tag === "field");
    expect(fields.map((field) => field.path)).toEqual([
        "/form/sheet[1]/group[1]/field[1]",
        "/form/sheet[1]/group[1]/field[2]",
        "/form/sheet[1]/group[2]/field[1]",
    ]);
    expect(findNode(tree, "/form/sheet[1]/group[2]/field[1]").attrs.name).toBe("phone");
    expect(findNode(tree, "/form/sheet[1]/group[3]")).toBe(null);
    expect(getParentPath("/form/sheet[1]/group[2]")).toBe("/form/sheet[1]");
    expect(getParentPath("/form")).toBe(null);
});

test("labels and visibility are read from the view first", () => {
    const tree = parseArch(ARCH);
    const fields = { name: { string: "Name" }, email: { string: "Email" } };
    const [name, email] = findAll(tree, (node) => node.tag === "field");
    expect(getNodeLabel(name, fields)).toBe("Name");
    expect(getNodeLabel(email, fields)).toBe("E-mail");
    expect(isAlwaysInvisible(name)).toBe(false);
    expect(isAlwaysInvisible(email)).toBe(true);
});

test("group-by filters are told apart from plain filters", () => {
    const tree = parseArch(`
        <search>
            <filter name="mine" domain="[('user_id', '=', uid)]"/>
            <filter name="by_date" context="{'group_by': 'create_date:month'}"/>
        </search>`);
    expect(tree.children.map(getGroupByField)).toEqual([null, "create_date"]);
});

test("simple conditions are parsed into rows, elaborate ones are left as text", () => {
    expect(parseCondition("")).toEqual({ connector: "and", rows: [] });
    expect(parseCondition("x_stage == 'done' and not x_active")).toEqual({
        connector: "and",
        rows: [
            { field: "x_stage", operator: "==", value: "done" },
            { field: "x_active", operator: "unset", value: "" },
        ],
    });
    expect(parseCondition("x_amount > 100 or x_user_id")).toEqual({
        connector: "or",
        rows: [
            { field: "x_amount", operator: ">", value: "100" },
            { field: "x_user_id", operator: "set", value: "" },
        ],
    });
    expect(parseCondition("a == 1 and b == 2 or c")).toBe(null);
    expect(parseCondition("x_stage in ('new', 'done')")).toBe(null);
});
