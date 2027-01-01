/**
 * Helpers to read a view architecture as a tree of plain nodes. A node is
 * `{ tag, attrs, children, path, text }` where `path` locates it by position,
 * e.g. `/form[1]/sheet[1]/group[2]/field[1]`: this is what the server expects
 * as the target of an operation.
 */

const TRUTHY = new Set(["1", "True", "true"]);

function buildNode(element, path) {
    const node = { tag: element.tagName, attrs: {}, children: [], path, text: "" };
    for (const attribute of element.attributes) {
        node.attrs[attribute.name] = attribute.value;
    }
    const counts = {};
    for (const child of element.children) {
        counts[child.tagName] = (counts[child.tagName] || 0) + 1;
        const childPath = `${path}/${child.tagName}[${counts[child.tagName]}]`;
        node.children.push(buildNode(child, childPath));
    }
    node.text = [...element.childNodes]
        .filter((child) => child.nodeType === Node.TEXT_NODE)
        .map((child) => child.nodeValue)
        .join("")
        .trim();
    return node;
}

export function parseArch(arch) {
    const root = new DOMParser().parseFromString(arch, "text/xml").documentElement;
    return buildNode(root, `/${root.tagName}`);
}

export function findNode(node, path) {
    if (!node || !path) {
        return null;
    }
    if (node.path === path) {
        return node;
    }
    if (!path.startsWith(`${node.path}/`)) {
        return null;
    }
    for (const child of node.children) {
        const found = findNode(child, path);
        if (found) {
            return found;
        }
    }
    return null;
}

export function getParentPath(path) {
    const index = path.lastIndexOf("/");
    return index > 0 ? path.slice(0, index) : null;
}

/** Return every descendant of `node` (itself included) matching `predicate`. */
export function findAll(node, predicate, result = []) {
    if (predicate(node)) {
        result.push(node);
    }
    for (const child of node.children) {
        findAll(child, predicate, result);
    }
    return result;
}

export function isTruthy(value) {
    return TRUTHY.has(value);
}

export function isAlwaysInvisible(node) {
    return isTruthy(node.attrs.invisible) || isTruthy(node.attrs.column_invisible);
}

/** Return the group-by field of a search filter, or null. */
export function getGroupByField(node) {
    const match = /['"]group_by['"]\s*:\s*['"]([\w:.]+)['"]/.exec(node.attrs.context || "");
    return match ? match[1].split(":")[0] : null;
}

export function getNodeLabel(node, fields) {
    if (node.attrs.string) {
        return node.attrs.string;
    }
    if (node.tag === "field") {
        return fields[node.attrs.name]?.string || node.attrs.name;
    }
    if (node.tag === "label" && node.attrs.for) {
        return fields[node.attrs.for]?.string || node.attrs.for;
    }
    return node.attrs.name || node.text || node.tag;
}
