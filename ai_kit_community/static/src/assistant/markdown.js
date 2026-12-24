import { markup } from "@odoo/owl";

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const PLACEHOLDER = "\u0000";

export function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, (char) => ESCAPES[char]);
}

/**
 * Format the inline marks of a line that is already HTML-escaped.
 */
function renderInline(escaped) {
    const codes = [];
    let text = escaped.replace(/`([^`\n]+)`/g, (_match, code) => {
        codes.push(code);
        return `${PLACEHOLDER}${codes.length - 1}${PLACEHOLDER}`;
    });
    text = text
        .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
        .replace(/__([^_\n]+)__/g, "<strong>$1</strong>")
        .replace(/(^|[^*\w])\*([^*\s][^*\n]*)\*(?!\w)/g, "$1<em>$2</em>")
        .replace(/(^|[^_\w])_([^_\s][^_\n]*)_(?!\w)/g, "$1<em>$2</em>")
        .replace(/~~([^~\n]+)~~/g, "<del>$1</del>")
        // Only web and mail links become anchors, so a model cannot emit a script URL.
        .replace(
            /\[([^\]\n]+)\]\(((?:https?:\/\/|mailto:)[^\s)]+)\)/g,
            '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
        );
    return text.replace(
        new RegExp(`${PLACEHOLDER}(\\d+)${PLACEHOLDER}`, "g"),
        (_match, index) => `<code>${codes[index]}</code>`
    );
}

function splitTableRow(line) {
    return line
        .trim()
        .replace(/^\||\|$/g, "")
        .split("|")
        .map((cell) => cell.trim());
}

function isTableSeparator(line) {
    return /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
}

/**
 * Convert the Markdown produced by a model into an HTML string.
 *
 * The input is escaped first and only a fixed set of tags is produced, so the
 * result is safe to render whatever the model wrote.
 *
 * @param {string} source
 * @returns {string}
 */
export function renderMarkdownToHtml(source) {
    const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
    const html = [];
    let paragraph = [];
    let list = null;

    const flushParagraph = () => {
        if (paragraph.length) {
            html.push(`<p>${paragraph.join("<br>")}</p>`);
            paragraph = [];
        }
    };
    const flushList = () => {
        if (list) {
            html.push(`<${list.tag}>${list.items.map((item) => `<li>${item}</li>`).join("")}</${list.tag}>`);
            list = null;
        }
    };
    const flush = () => {
        flushParagraph();
        flushList();
    };

    for (let index = 0; index < lines.length; index++) {
        const line = lines[index];
        const fence = line.match(/^\s*```\s*([\w+-]*)\s*$/);
        if (fence) {
            flush();
            const code = [];
            index++;
            while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) {
                code.push(lines[index]);
                index++;
            }
            html.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
            continue;
        }
        if (!line.trim()) {
            flush();
            continue;
        }
        const heading = line.match(/^(#{1,6})\s+(.*)$/);
        if (heading) {
            flush();
            // Headings are shifted down: an answer sits inside a panel, not at page level.
            const level = Math.min(6, heading[1].length + 2);
            html.push(`<h${level}>${renderInline(escapeHtml(heading[2]))}</h${level}>`);
            continue;
        }
        if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
            flush();
            html.push("<hr>");
            continue;
        }
        if (line.includes("|") && index + 1 < lines.length && isTableSeparator(lines[index + 1])) {
            flush();
            const head = splitTableRow(line);
            const rows = [];
            index += 2;
            while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
                rows.push(splitTableRow(lines[index]));
                index++;
            }
            index--;
            const headHtml = head.map((cell) => `<th>${renderInline(escapeHtml(cell))}</th>`).join("");
            const bodyHtml = rows
                .map(
                    (row) =>
                        `<tr>${row.map((cell) => `<td>${renderInline(escapeHtml(cell))}</td>`).join("")}</tr>`
                )
                .join("");
            html.push(
                `<table class="table table-sm table-bordered"><thead><tr>${headHtml}</tr></thead><tbody>${bodyHtml}</tbody></table>`
            );
            continue;
        }
        const quote = line.match(/^\s*>\s?(.*)$/);
        if (quote) {
            flush();
            html.push(`<blockquote>${renderInline(escapeHtml(quote[1]))}</blockquote>`);
            continue;
        }
        const bullet = line.match(/^\s*[-*+]\s+(.*)$/);
        const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
        if (bullet || numbered) {
            flushParagraph();
            const tag = bullet ? "ul" : "ol";
            if (list && list.tag !== tag) {
                flushList();
            }
            list = list || { tag, items: [] };
            list.items.push(renderInline(escapeHtml((bullet || numbered)[1])));
            continue;
        }
        if (list && /^\s{2,}\S/.test(line)) {
            // Continuation line of the previous list item.
            list.items[list.items.length - 1] += `<br>${renderInline(escapeHtml(line.trim()))}`;
            continue;
        }
        flushList();
        paragraph.push(renderInline(escapeHtml(line)));
    }
    flush();
    return html.join("");
}

/**
 * @param {string} source
 * @returns {ReturnType<typeof markup>}
 */
export function renderMarkdown(source) {
    return markup(renderMarkdownToHtml(source));
}
