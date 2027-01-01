import { Component, t, useProps } from "@odoo/owl";
import { getNodeLabel, isAlwaysInvisible, isTruthy } from "../utils/arch";
import { getFieldIcon } from "../utils/field_types";

/**
 * Behaviour shared by everything drawn on the canvas: selecting a node,
 * dragging it and showing where a dragged element would land.
 */
export class CanvasBase extends Component {
    props = useProps({ editor: t.any() });

    getEditor() {
        return this.props.editor;
    }

    getTree() {
        return this.props.editor.state.tree;
    }

    getField(node) {
        return this.props.editor.getFields()[node.attrs.name] || null;
    }

    getLabel(node) {
        return getNodeLabel(node, this.props.editor.getFields());
    }

    getIcon(node) {
        return getFieldIcon(this.getField(node)?.type);
    }

    isRequired(node) {
        return isTruthy(node.attrs.required) || Boolean(this.getField(node)?.required);
    }

    isVisible(node) {
        return this.props.editor.state.showInvisible || !isAlwaysInvisible(node);
    }

    getNodeClass(node) {
        const editor = this.props.editor;
        return {
            o_studio_community_selected: editor.isSelected(node.path),
            o_studio_community_hidden: isAlwaysInvisible(node),
            [editor.getDropClass(node.path)]: Boolean(editor.getDropClass(node.path)),
        };
    }

    onSelect(ev, node) {
        ev.stopPropagation();
        this.props.editor.select(node.path);
    }

    onDragStart(ev, node) {
        this.props.editor.onDragStart(ev, { kind: "move", path: node.path });
    }
}
