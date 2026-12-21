import { Component, onMounted, onWillDestroy, proxy, signal, useProps } from "@odoo/owl";

const TILE = 256;
const W = 760; // virtual canvas width; its height follows the panel's aspect so nothing is cropped
const H = 300; // until the panel is measured
const PAD_X = 150;
const PAD_Y = 70;
const TILE_URL = "https://tile.openstreetmap.org";

function project(lat, lon, z) {
    const size = TILE * 2 ** z;
    const clamped = Math.max(Math.min(lat, 85), -85);
    const sin = Math.sin((clamped * Math.PI) / 180);
    return [((lon + 180) / 360) * size, (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * size];
}

function hasPoint(p) {
    return p && typeof p.lat === "number" && typeof p.lon === "number";
}

/**
 * Static OpenStreetMap route map: raster tiles + an SVG arc from A to B.
 * No map library; a handful of tiles per render (OSM tile usage policy).
 *
 * Props: from {lat, lon, label}, to {lat, lon, label}
 */
export class RouteMap extends Component {
    static template = "freight_management_system.RouteMap";
    props = useProps();
    root = signal.ref();
    canvas = proxy({ h: H });

    setup() {
        const observer = new ResizeObserver(() => {
            const el = this.root();
            if (el && el.clientWidth) {
                const h = Math.round((W * el.clientHeight) / el.clientWidth);
                this.canvas.h = Math.min(Math.max(h, 200), 1200);
            }
        });
        onMounted(() => observer.observe(this.root()));
        onWillDestroy(() => observer.disconnect());
    }

    get view() {
        const H = this.canvas.h;
        const a = hasPoint(this.props.from) ? { ...this.props.from } : null;
        const b = hasPoint(this.props.to) ? { ...this.props.to } : null;
        if (!a && !b) {
            return null;
        }
        if (a && b) {
            // shortest way round the globe
            if (b.lon - a.lon > 180) {
                b.lon -= 360;
            } else if (a.lon - b.lon > 180) {
                b.lon += 360;
            }
        }
        const points = [a, b].filter(Boolean);
        let z = 9;
        if (points.length === 2) {
            for (z = 12; z > 1; z--) {
                const [ax, ay] = project(a.lat, a.lon, z);
                const [bx, by] = project(b.lat, b.lon, z);
                if (Math.abs(ax - bx) <= W - 2 * PAD_X && Math.abs(ay - by) <= H - 2 * PAD_Y) {
                    break;
                }
            }
        }
        const px = points.map((p) => project(p.lat, p.lon, z));
        const cx = px.reduce((s, p) => s + p[0], 0) / px.length;
        const cy = px.reduce((s, p) => s + p[1], 0) / px.length;
        const ox = cx - W / 2;
        const oy = cy - H / 2;
        const n = 2 ** z;
        const tiles = [];
        for (let tx = Math.floor(ox / TILE) - 1; tx <= Math.floor((ox + W) / TILE) + 1; tx++) {
            for (let ty = Math.floor(oy / TILE); ty <= Math.floor((oy + H) / TILE); ty++) {
                if (ty < 0 || ty >= n) {
                    continue;
                }
                const wx = ((tx % n) + n) % n;
                tiles.push({ key: `${z}/${tx}/${ty}`, href: `${TILE_URL}/${z}/${wx}/${ty}.png`, x: tx * TILE - ox, y: ty * TILE - oy });
            }
        }
        const local = px.map(([x, y]) => [x - ox, y - oy]);
        const view = { tiles, w: W, h: H, a: a && local[0], b: null, path: null };
        if (a && b) {
            view.b = local[1];
            const [x1, y1] = local[0];
            const [x2, y2] = local[1];
            const len = Math.hypot(x2 - x1, y2 - y1) || 1;
            // gentle arc: midpoint pushed along the normal that points up the map
            let nx = -(y2 - y1) / len;
            let ny = (x2 - x1) / len;
            if (ny > 0) {
                nx = -nx;
                ny = -ny;
            }
            const mx = (x1 + x2) / 2 + nx * len * 0.18;
            const my = (y1 + y2) / 2 + ny * len * 0.18;
            view.path = `M${x1.toFixed(1)},${y1.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`;
        } else if (!a) {
            view.b = local[0];
        }
        return view;
    }
}
