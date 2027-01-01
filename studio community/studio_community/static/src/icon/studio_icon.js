import { Component, t, useProps } from "@odoo/owl";

/**
 * Stroke icons drawn on a 24px grid. Each entry is the `d` attribute of a
 * single path.
 */
export const STUDIO_ICONS = {
    plus: "M12 5v14M5 12h14",
    close: "M6 6l12 12M18 6L6 18",
    check: "M5 12.5l4.5 4.5L19 7.5",
    chevron_right: "M9 6l6 6-6 6",
    chevron_down: "M6 9l6 6 6-6",
    chevron_left: "M15 6l-6 6 6 6",
    arrow_right: "M5 12h14M13 6l6 6-6 6",
    undo: "M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3",
    redo: "M15 14l5-5-5-5M20 9H10a6 6 0 000 12h3",
    reset: "M4 12a8 8 0 108-8H8M11 1L8 4l3 3",
    trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6",
    pencil: "M4 20l1-4L16 5l3 3L8 19l-4 1zM14 7l3 3",
    eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z",
    eye_off:
        "M3 3l18 18M10.6 5.2A9.7 9.7 0 0112 5c6 0 10 7 10 7a17 17 0 01-3 3.8M6.5 6.6C3.7 8.4 2 12 2 12s4 7 10 7c1.6 0 3-.4 4.3-1M9.9 9.9a3 3 0 004.2 4.2",
    search: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
    apps: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM17 14v6M14 17h6",
    db: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6",
    field: "M3 7h18v10H3zM7 10v4",
    menu: "M4 6h16M4 12h16M4 18h10",
    lock: "M6 11h12v9H6zM8 11V8a4 4 0 018 0v3",
    package: "M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM4 7.5l8 4.5 8-4.5M12 12v9",
    history: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 8v4l3 2",
    text: "M5 6h14M12 6v13M9 19h6",
    lines: "M4 6h16M4 10h16M4 14h16M4 18h9",
    number: "M9 4L7 20M17 4l-2 16M4 9h16M3 15h16",
    decimal: "M4 18h.01M9 6h4v12H9zM16 6h4v12h-4z",
    calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    clock: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 8v4l3 2",
    checkbox: "M4 4h16v16H4zM8 12l3 3 5-6",
    list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
    link: "M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1",
    one2many: "M4 5h16v5H4zM4 14h16v5H4zM12 10v4",
    many2many: "M4 4h7v7H4zM13 13h7v7h-7zM11 7.5h4.5V13M13 16.5H8.5V11",
    image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M9 9h.01",
    file: "M6 3h8l4 4v14H6zM14 3v4h4",
    money: "M12 3v18M16 7.5c0-1.7-1.8-2.5-4-2.5s-4 1-4 3 1.8 2.7 4 3.2 4 1.2 4 3.3-1.8 3-4 3-4-.9-4-2.5",
    code: "M8 8l-4 4 4 4M16 8l4 4-4 4M13 5l-2 14",
    columns: "M4 5h16v14H4zM12 5v14",
    tabs: "M3 8h18v12H3zM3 8V5h6v3M9 5h6v3",
    minus: "M4 12h16",
    button: "M4 8h16v8H4zM9 12h6",
    filter: "M4 5h16l-6 7v6l-4 2v-8L4 5z",
    layers: "M12 4l8 4-8 4-8-4 8-4zM4 12l8 4 8-4M4 16l8 4 8-4",
    kanban: "M4 4h4v14H4zM10 4h4v9h-4zM16 4h4v12h-4z",
    table: "M4 5h16v14H4zM4 10h16M4 15h16M10 5v14",
    form: "M5 3h14v18H5zM8 8h8M8 12h8M8 16h5",
    pivot: "M4 4h16v16H4zM4 9h16M9 9v11",
    graph: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3",
    desktop: "M3 5h18v11H3zM8 20h8M12 16v4",
    tablet: "M6 3h12v18H6zM11 18h2",
    phone: "M8 3h8v18H8zM11 18h2",
    settings: "M4 7h10M18 7h2M4 17h2M10 17h10M14 5v4M6 15v4",
    grip: "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
    external: "M14 4h6v6M20 4l-9 9M18 13v7H4V6h7",
    sparkle: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2 2-6z",
    users: "M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 4.5a3.5 3.5 0 010 6.5M21 20c0-2.8-1.7-5-4-5.7",
    print: "M7 8V3h10v5M7 17H4V8h16v9h-3M7 14h10v7H7z",
    bolt: "M13 3L5 14h6l-1 7 8-11h-6l1-7z",
    home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
    star: "M12 4l2.5 5 5.5.8-4 3.9.9 5.5-4.9-2.6-4.9 2.6.9-5.5-4-3.9 5.5-.8L12 4z",
    tag: "M4 4h8l8 8-8 8-8-8V4zM8.5 8.5h.01",
    info: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 11v5M12 8h.01",
    warning: "M12 4l9 16H3L12 4zM12 10v4M12 17h.01",
};

export class StudioIcon extends Component {
    static template = "studio_community.StudioIcon";
    props = useProps({
        name: t.string(),
        size: t.number().optional(18),
        className: t.string().optional(""),
    });

    getPath() {
        return STUDIO_ICONS[this.props.name] || STUDIO_ICONS.field;
    }
}
