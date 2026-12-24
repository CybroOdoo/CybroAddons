import { describe, expect, test } from "@odoo/hoot";

import { renderMarkdownToHtml } from "@ai_kit_community/assistant/markdown";

describe.current.tags("headless");

test("paragraphs and line breaks", () => {
    expect(renderMarkdownToHtml("one\ntwo\n\nthree")).toBe("<p>one<br>two</p><p>three</p>");
    expect(renderMarkdownToHtml("")).toBe("");
    expect(renderMarkdownToHtml(null)).toBe("");
});

test("inline marks", () => {
    expect(renderMarkdownToHtml("a **bold** and *italic* and `code` and ~~gone~~")).toBe(
        "<p>a <strong>bold</strong> and <em>italic</em> and <code>code</code> and <del>gone</del></p>"
    );
    expect(renderMarkdownToHtml("snake_case_name and 2*3*4")).toBe("<p>snake_case_name and 2*3*4</p>");
    expect(renderMarkdownToHtml("`**not bold**`")).toBe("<p><code>**not bold**</code></p>");
});

test("html is escaped", () => {
    expect(renderMarkdownToHtml('<img src=x onerror="alert(1)">')).toBe(
        "<p>&lt;img src=x onerror=&quot;alert(1)&quot;&gt;</p>"
    );
    expect(renderMarkdownToHtml("```\n<script>alert(1)</script>\n```")).toBe(
        "<pre><code>&lt;script&gt;alert(1)&lt;/script&gt;</code></pre>"
    );
});

test("only web and mail links become anchors", () => {
    expect(renderMarkdownToHtml("[Odoo](https://www.odoo.com/page?a=1&b=2)")).toBe(
        '<p><a href="https://www.odoo.com/page?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">Odoo</a></p>'
    );
    expect(renderMarkdownToHtml("[x](javascript:alert(1))")).toBe("<p>[x](javascript:alert(1))</p>");
    expect(renderMarkdownToHtml('[x](https://a.b/"onmouseover="alert(1))')).not.toInclude('"onmouseover="');
});

test("headings, rules and quotes", () => {
    expect(renderMarkdownToHtml("# Title\n## Sub\n---\n> quoted")).toBe(
        "<h3>Title</h3><h4>Sub</h4><hr><blockquote>quoted</blockquote>"
    );
});

test("lists", () => {
    expect(renderMarkdownToHtml("- one\n- two\n  more\n\n1. first\n2. second")).toBe(
        "<ul><li>one</li><li>two<br>more</li></ul><ol><li>first</li><li>second</li></ol>"
    );
    expect(renderMarkdownToHtml("intro\n* a\n1) b")).toBe("<p>intro</p><ul><li>a</li></ul><ol><li>b</li></ol>");
});

test("fenced code keeps its content", () => {
    expect(renderMarkdownToHtml("```python\nx = 1\n\n**y**\n```\nafter")).toBe(
        "<pre><code>x = 1\n\n**y**</code></pre><p>after</p>"
    );
    expect(renderMarkdownToHtml("```\nunfinished")).toBe("<pre><code>unfinished</code></pre>");
});

test("tables", () => {
    const html = renderMarkdownToHtml("| Name | Qty |\n|---|---:|\n| **A** | 1 |\n| B | 2 |\n\nend");
    expect(html).toBe(
        '<table class="table table-sm table-bordered"><thead><tr><th>Name</th><th>Qty</th></tr></thead>' +
            "<tbody><tr><td><strong>A</strong></td><td>1</td></tr><tr><td>B</td><td>2</td></tr></tbody></table><p>end</p>"
    );
    expect(renderMarkdownToHtml("a | b")).toBe("<p>a | b</p>");
});
