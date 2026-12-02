// Blocks -> A4 Word document in report template A colours.
// Table widths, rows that never split, repeated header rows and the Hangul/Latin spacing fix come from
// the S1 method report builder (experiments/boundary_detection/20261020_s1bench_unified/tools/docx_build).
"use strict";
const fs = require("fs");
const path = require("path");
const JSZip = require("jszip");
const {
  AlignmentType, BorderStyle, Bookmark, Document, ExternalHyperlink, Footer, Header, HeadingLevel, ImageRun,
  InternalHyperlink, LevelFormat, PageNumber, Packer, Paragraph, ShadingType, Table, TableCell, TableRow, TextRun,
  VerticalAlign, WidthType,
} = require("docx");
const { inline, plain, NUMERIC } = require("./parse");

const FONT = { ascii: "Malgun Gothic", eastAsia: "Malgun Gothic", hAnsi: "Malgun Gothic", cs: "Malgun Gothic" };
const MONO = { ascii: "Consolas", eastAsia: "Malgun Gothic", hAnsi: "Consolas", cs: "Consolas" };
// E = team design (2026-10-22, S15P31E109-153): ink headings, cool grey fills, blue links. A = the earlier template A colours.
const THEMES = {
  E: { ink: "14181F", muted: "7A828F", line: "E2E5EA", fill: "F3F5F8", primary: "2A78D6", heading: "14181F", code: "F3F5F8" },
  A: { ink: "242B2F", muted: "6B767C", line: "D9E1E4", fill: "EEF4F1", primary: "08715B", heading: "08715B", code: "F1F3F4" },
};
let C = THEMES.E;
const PAGE_W = 11906, MARGIN = 1134, CONTENT_W = PAGE_W - 2 * MARGIN;   // A4, 20 mm margins
const IMG_MAX_PX = 605;                                                    // 6.3 in, the figures' design width

function runs(text, base = {}) {
  return inline(text).map((t) => {
    const o = { ...base, bold: base.bold || t.bold || undefined };
    if (t.kind === "code") return new TextRun({ text: t.text, ...o, font: MONO, size: (base.size || 20) - 2,
      shading: { type: ShadingType.CLEAR, color: "auto", fill: C.code } });
    if (t.kind === "link") {
      if (/^https?:/.test(t.href)) return new ExternalHyperlink({ link: t.href, children: [new TextRun({ text: t.text, ...o, color: C.primary, underline: {} })] });
      return new TextRun({ text: t.text, ...o });
    }
    return new TextRun({ text: t.text, ...o });
  });
}

// rough printed width in em (Malgun Gothic)
const vis = (s) => [...s].reduce((a, ch) => a + (/[ᄀ-ᇿ　-鿿가-힯＀-￯]/.test(ch) ? 1 : /[0-9]/.test(ch) ? 0.56 : /[ .,:;]/.test(ch) ? 0.3 : /[/·()\-]/.test(ch) ? 0.4 : 0.72), 0);
const longestWord = (s) => Math.max(0, ...s.split(/\s+/).map(vis));

function columnWidths(head, rows, total, size) {
  const em = (size / 2) * 20, pad = 300, n = head.length, min = [], want = [];
  for (let c = 0; c < n; c++) {
    const cells = rows.map((r) => plain(r[c] || ""));
    const lens = cells.map(vis).sort((x, y) => x - y);
    const p80 = lens.length ? lens[Math.ceil(0.8 * (lens.length - 1))] : 0;
    const word = Math.max(Math.min(Math.max(0, ...cells.map(longestWord)), 13), longestWord(plain(head[c])), 1.2);
    const numeric = cells.every((x) => /^[0-9.,/ %±()\-−+]*$/.test(x));
    const one = numeric ? lens[lens.length - 1] || 0 : p80 <= 8 ? p80 : 0;
    min.push(Math.max(word, one) * em + pad);
    want.push(Math.max(Math.min(p80, 28), word) * em + pad);
  }
  const sum = (v) => v.reduce((x, y) => x + y, 0);
  let w;
  if (sum(want) <= total) w = want.map((x) => x + ((total - sum(want)) * x) / sum(want));
  else if (sum(min) <= total) {
    const extra = want.map((x, c) => x - min[c]);
    w = min.map((x, c) => x + ((total - sum(min)) * extra[c]) / (sum(extra) || 1));
  } else w = min.map((x) => (x * total) / sum(min));
  const out = w.map(Math.round);
  out[n - 1] += total - sum(out);
  return out;
}

function table(b) {
  const n = b.head.length;
  const size = n >= 6 ? 16 : 18;
  const numeric = b.head.map((_, c) => b.align[c] === "right" || (b.rows.length > 0 && b.rows.every((r) => NUMERIC.test(plain(r[c] || "")))));
  const widths = b.meta ? [2200, CONTENT_W - 2200] : columnWidths(b.head, b.rows, CONTENT_W, size);
  const rule = { style: BorderStyle.SINGLE, size: 4, color: C.line };
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  // tables up to 20 rows stay on one page: every row but the last keeps with the next
  const together = b.rows.length <= 20;
  const cell = (text, c, head, last) => new TableCell({
    width: { size: widths[c], type: WidthType.DXA },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    verticalAlign: VerticalAlign.TOP,
    shading: head || (b.meta && c === 0) ? { type: ShadingType.CLEAR, color: "auto", fill: C.fill } : undefined,
    borders: { top: none, left: none, right: none, bottom: head ? { style: BorderStyle.SINGLE, size: 8, color: "9AA6AD" } : rule },
    children: [new Paragraph({ alignment: numeric[c] && !head ? AlignmentType.RIGHT : AlignmentType.LEFT,
      spacing: { before: 0, after: 0, line: 260 }, keepNext: together && !last ? true : undefined,
      children: runs(text, { size, bold: head || (b.meta && c === 0) || undefined, color: b.meta && c === 0 ? C.muted : undefined }) })],
  });
  const body = b.rows.map((r, ri) => new TableRow({ cantSplit: true, children: b.head.map((_, c) => cell(r[c] || "", c, false, ri === b.rows.length - 1)) }));
  const head = new TableRow({ tableHeader: true, cantSplit: true, children: b.head.map((h, c) => cell(h, c, true, false)) });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: widths,
    borders: { top: rule, bottom: rule, left: none, right: none, insideHorizontal: rule, insideVertical: none },
    rows: b.meta ? body : [head, ...body],
  });
}

function pngFor(src, baseDir) {
  let file = path.resolve(baseDir, decodeURIComponent(src));
  if (/\.svg$/i.test(file)) file = file.replace(/\.svg$/i, ".png");     // Word needs the PNG twin benchmark_style.save writes
  if (!fs.existsSync(file)) return null;
  const data = fs.readFileSync(file);
  if (data.readUInt32BE(0) !== 0x89504e47) return null;
  return { data, w: data.readUInt32BE(16), h: data.readUInt32BE(20), file };
}

function render(blocks, { baseDir, warn = console.warn } = {}) {
  const out = [], toc = [];
  let title = "", listNo = 0, h2 = 0, metaDone = false;
  for (let k = 0; k < blocks.length; k++) {
    const b = blocks[k], next = blocks[k + 1];
    if (b.type === "title") {
      title = plain(b.text);
      out.push(new Paragraph({ heading: HeadingLevel.TITLE, children: runs(b.text) }));
    } else if (b.type === "h2") {
      h2++;
      const id = `sec${h2}`;
      toc.push({ id, text: plain(b.text) });
      out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new Bookmark({ id, children: runs(b.text) })] }));
    } else if (b.type === "h3") {
      out.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: runs(b.text) }));
    } else if (b.type === "table") {
      out.push(table(b));
      out.push(new Paragraph({ spacing: { before: 0, after: 120 }, children: [] }));
      if (b.meta && !metaDone) { metaDone = true; out.push("__TOC__"); }
    } else if (b.type === "image") {
      const img = pngFor(b.src, baseDir);
      if (!img) { warn(`image not found or not PNG (looked for a .png twin): ${b.src}`); continue; }
      const width = Math.min(IMG_MAX_PX, img.w);
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: next && next.type === "caption", spacing: { before: 200, after: 60 },
        children: [new ImageRun({ type: "png", data: img.data, transformation: { width, height: Math.round((img.h / img.w) * width) },
          altText: { title: b.alt, description: b.alt, name: b.alt || "figure" } })] }));
    } else if (b.type === "caption") {
      // a table caption sits above its table, a figure caption below its figure
      out.push(new Paragraph({ style: "Caption", keepNext: next && next.type === "table", children: runs(b.text, { size: 18 }) }));
    } else if (b.type === "list") {
      listNo++;
      for (const it of b.items) {
        out.push(new Paragraph({ numbering: it.ordered ? { reference: "numbers", level: it.level, instance: listNo } : { reference: "bullets", level: it.level },
          spacing: { before: 0, after: 60 }, children: runs(it.text) }));
      }
      out.push(new Paragraph({ spacing: { before: 0, after: 60 }, children: [] }));
    } else if (b.type === "code") {
      b.lines.forEach((c, j) => out.push(new Paragraph({ shading: { type: ShadingType.CLEAR, color: "auto", fill: C.code },
        spacing: { before: j === 0 ? 120 : 0, after: j === b.lines.length - 1 ? 160 : 0, line: 250 }, indent: { left: 120, right: 120 },
        children: [new TextRun({ text: c || " ", font: MONO, size: 15 })] })));
    } else if (b.type === "rule") {
      out.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: C.line, space: 4 } }, children: [] }));
    } else {
      // a paragraph that is only a bold phrase works as a run-in heading: keep it with what follows
      const lead = /^\*\*[^*]+\*\*:?$/.test(b.text);
      out.push(new Paragraph({ keepNext: lead || undefined, children: runs(b.text) }));
    }
  }
  const tocBlock = toc.length < 3 ? [] : [
    new Paragraph({ spacing: { before: 240, after: 80 }, children: [new TextRun({ text: "목차", bold: true, size: 22 })] }),
    ...toc.map((t) => new Paragraph({ spacing: { before: 0, after: 40 }, indent: { left: 200 },
      children: [new InternalHyperlink({ anchor: t.id, children: [new TextRun({ text: t.text, size: 19, color: C.ink })] })] })),
  ];
  return { title, children: out.flatMap((b) => (b === "__TOC__" ? tocBlock : [b])) };
}

const LEVELS = (fmt, text) => [0, 1, 2].map((level) => ({ level, format: fmt, text: text(level), alignment: AlignmentType.LEFT,
  style: { paragraph: { indent: { left: 400 + 360 * level, hanging: 280 } } } }));

async function toDocx(blocks, { baseDir, outFile, header, theme = "E" }) {
  if (!THEMES[theme]) throw new Error(`unknown theme ${theme} (E, A)`);
  C = THEMES[theme];
  const { title, children } = render(blocks, { baseDir });
  const doc = new Document({
    title, creator: "tools/reports/md_report",
    styles: {
      default: { document: { run: { font: FONT, size: 20, color: C.ink }, paragraph: { spacing: { after: 100, line: 300 } } } },
      paragraphStyles: [
        { id: "Title", name: "Title", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 34, bold: true, color: C.ink }, paragraph: { spacing: { before: 0, after: 280, line: 360 } } },
        { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 28, bold: true, color: C.heading },
          paragraph: { spacing: { before: 400, after: 160 }, keepNext: true, outlineLevel: 0,
            border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: C.line, space: 4 } } } },
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 23, bold: true, color: C.ink }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 1 } },
        { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 18, color: C.muted }, paragraph: { spacing: { before: 40, after: 200, line: 270 }, alignment: AlignmentType.CENTER } },
      ],
    },
    numbering: { config: [
      { reference: "bullets", levels: LEVELS(LevelFormat.BULLET, (l) => ["•", "–", "·"][l]) },
      { reference: "numbers", levels: LEVELS(LevelFormat.DECIMAL, (l) => `%${l + 1}.`) },
    ] },
    sections: [{
      properties: { page: { size: { width: PAGE_W, height: 16838 },
        margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN, header: 560, footer: 560 } } },
      headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
        children: [new TextRun({ text: header || title, size: 15, color: C.muted })] })] }) },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
        children: [new TextRun({ children: [PageNumber.CURRENT], size: 16, color: C.muted })] })] }) },
      children,
    }],
  });
  // Word adds space between Hangul and Latin letters/digits by default; turn it off so text reads as written.
  const zip = await JSZip.loadAsync(await Packer.toBuffer(doc));
  const xml = await zip.file("word/styles.xml").async("string");
  const fixed = xml.replace("<w:pPrDefault><w:pPr>", '<w:pPrDefault><w:pPr><w:autoSpaceDE w:val="0"/><w:autoSpaceDN w:val="0"/>');
  if (fixed === xml) throw new Error("pPrDefault not found in styles.xml");
  zip.file("word/styles.xml", fixed);
  const buf = await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" });
  fs.writeFileSync(outFile, buf);
  return outFile;
}

module.exports = { toDocx };
