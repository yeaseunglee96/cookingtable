// Render report/S1_후보검출_방법별_특성_보고서.md as an A4 Word document (figures embedded).
//
//   cd tools/docx_build && npm install && node build_report_docx.js
//
// Handles the markdown subset the report uses: #/##/### headings, paragraphs, "- " and "1. " lists,
// pipe tables, images on their own line, fenced code, **bold** and `code`.
const fs = require("fs");
const path = require("path");
const JSZip = require("jszip");
const {
  AlignmentType, Bookmark, BorderStyle, Document, Footer, Header, HeadingLevel, ImageRun, InternalHyperlink,
  LevelFormat, PageBreak, PageNumber, Packer, Paragraph, ShadingType, Table, TableCell, TableRow, TextRun,
  VerticalAlign, WidthType,
} = require("docx");

const ROOT = path.resolve(__dirname, "..", "..");
const SRC = path.join(ROOT, "report", "S1_후보검출_방법별_특성_보고서.md");
const OUT = SRC.replace(/\.md$/, ".docx");

const FONT = { ascii: "Malgun Gothic", eastAsia: "Malgun Gothic", hAnsi: "Malgun Gothic", cs: "Malgun Gothic" };
const MONO = { ascii: "Consolas", eastAsia: "Malgun Gothic", hAnsi: "Consolas", cs: "Consolas" };
const INK = "1D2327", MUTED = "5B6670", LINE = "D5DCE0", SOFT = "F2F4F5", CODE_BG = "F1F3F4";
const PAGE_W = 11906, MARGIN = 1134;            // A4, 20 mm margins
const CONTENT_W = PAGE_W - 2 * MARGIN;          // 9638 DXA
const IMG_MAX_PX = 605;                         // 6.3 in at 96 px/in, the figures' design width

// ---------- inline: **bold**, `code` -------------------------------------------------------------
function inline(text, base = {}) {
  const runs = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) runs.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const tok = m[0];
    if (tok.startsWith("**")) runs.push(...inline(tok.slice(2, -2), { ...base, bold: true }));
    else runs.push(new TextRun({ text: tok.slice(1, -1), ...base, font: MONO, size: (base.size || 20) - 2,
                                  shading: { type: ShadingType.CLEAR, color: "auto", fill: CODE_BG } }));
    last = m.index + tok.length;
  }
  if (last < text.length) runs.push(new TextRun({ text: text.slice(last), ...base }));
  return runs;
}

// ---------- tables -------------------------------------------------------------------------------
const NUM = /^[−+\-]?[0-9][0-9.,/ %초]*$/;
const plain = (s) => s.replace(/\*\*/g, "").replace(/`/g, "");
const splitRow = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

// rough printed width in em (Malgun Gothic): Hangul/CJK 1, digits 0.56, punctuation and spaces 0.3-0.4, other Latin 0.72
const vis = (s) => [...s].reduce((a, ch) => a + (/[\u1100-\u11ff\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]/.test(ch) ? 1 : /[0-9]/.test(ch) ? 0.56 : /[ .,:;]/.test(ch) ? 0.3 : /[/·()\-]/.test(ch) ? 0.4 : 0.72), 0);
const longestWord = (s) => Math.max(0, ...s.split(/\s+/).map(vis));

function columnWidths(head, rows, total, size) {
  // Each column gets at least its longest unbreakable word (or header word) on one line, and short columns
  // their typical cell on one line; the rest of the width follows the typical cell width (80th
  // percentile, capped so prose columns wrap instead).
  const em = (size / 2) * 20;                   // DXA per em at this font size
  const pad = 300;                              // cell margins plus slack
  const n = head.length;
  const min = [], want = [];
  for (let c = 0; c < n; c++) {
    const cells = rows.map((r) => plain(r[c] || ""));
    const lens = cells.map(vis).sort((x, y) => x - y);
    const p80 = lens.length ? lens[Math.ceil(0.8 * (lens.length - 1))] : 0;
    const word = Math.max(Math.min(Math.max(0, ...cells.map(longestWord)), 13), longestWord(plain(head[c])), 1.2);
    const numeric = cells.every((x) => /^[0-9.,/ %±()\-−+]*$/.test(x));
    const one = numeric ? lens[lens.length - 1] || 0 : p80 <= 8 ? p80 : 0;   // number and short columns stay on one line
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

function makeTable(lines, opts = {}) {
  const head = splitRow(lines[0]);
  const rows = lines.slice(2).map(splitRow);
  const n = head.length;
  const size = n >= 6 ? 16 : 18;               // 8 pt for wide tables, 9 pt otherwise
  const numeric = head.map((_, c) => rows.length > 0 && rows.every((r) => NUM.test(plain(r[c] || ""))));
  const widths = opts.meta ? [2100, CONTENT_W - 2100] : columnWidths(head, rows, CONTENT_W, size);
  const rule = { style: BorderStyle.SINGLE, size: 4, color: LINE };
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const cell = (text, c, isHead) => new TableCell({
    width: { size: widths[c], type: WidthType.DXA },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    verticalAlign: VerticalAlign.TOP,
    shading: isHead || (opts.meta && c === 0) ? { type: ShadingType.CLEAR, color: "auto", fill: SOFT } : undefined,
    borders: { top: none, left: none, right: none,
               bottom: isHead ? { style: BorderStyle.SINGLE, size: 8, color: "9AA6AD" } : rule },
    children: [new Paragraph({
      alignment: numeric[c] ? AlignmentType.RIGHT : AlignmentType.LEFT,
      spacing: { before: 0, after: 0, line: 260 },
      children: inline(text, { size, bold: isHead || undefined, color: opts.meta && c === 0 ? MUTED : undefined }),
    })],
  });
  const body = rows.map((r) => new TableRow({ cantSplit: true, children: head.map((_, c) => cell(r[c] || "", c, false)) }));
  const headRow = new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, c) => cell(h, c, true)) });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA },
    columnWidths: widths,
    borders: { top: rule, bottom: rule, left: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
               right: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
               insideHorizontal: rule, insideVertical: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" } },
    rows: opts.meta ? body : [headRow, ...body],
  });
}

// ---------- images -------------------------------------------------------------------------------
function pngSize(buf) {
  return { w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
}

function image(src, alt, keepNext) {
  const file = path.resolve(path.dirname(SRC), src);
  const data = fs.readFileSync(file);
  const { w, h } = pngSize(data);
  const width = Math.min(IMG_MAX_PX, w);
  return new Paragraph({
    alignment: AlignmentType.CENTER, keepNext, spacing: { before: 200, after: 60 },
    children: [new ImageRun({ type: "png", data, transformation: { width, height: Math.round((h / w) * width) },
                              altText: { title: alt, description: alt, name: alt } })],
  });
}

// ---------- block parser -------------------------------------------------------------------------
function build(md) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const out = [];
  const toc = [];
  let i = 0, listNo = 0, tableNo = 0, h2No = 0;
  let title = "";

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    if (line.startsWith("```")) {                       // fenced code: one shaded paragraph per line
      const code = [];
      for (i++; i < lines.length && !lines[i].startsWith("```"); i++) code.push(lines[i]);
      i++;
      code.forEach((c, k) => out.push(new Paragraph({
        shading: { type: ShadingType.CLEAR, color: "auto", fill: CODE_BG },
        spacing: { before: k === 0 ? 120 : 0, after: k === code.length - 1 ? 160 : 0, line: 250 },
        indent: { left: 120, right: 120 },
        children: [new TextRun({ text: c || " ", font: MONO, size: 15 })],
      })));
      continue;
    }

    let m;
    if ((m = /^(#{1,3}) (.*)$/.exec(line))) {
      const level = m[1].length, text = m[2].trim();
      if (level === 1) {
        title = text;
        out.push(new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun(text)] }));
      } else if (level === 2) {
        h2No++;
        const id = `sec${h2No}`;
        toc.push({ id, text });
        // page break before the summary (after the cover block) and before the appendices
        const brk = h2No === 1 || text.startsWith("부록 A");
        out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: brk,
                                 children: [new Bookmark({ id, children: [new TextRun(text)] })] }));
      } else {
        out.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: inline(text) }));
      }
      i++;
      continue;
    }

    if (line.startsWith("|")) {
      const block = [];
      while (i < lines.length && lines[i].startsWith("|")) block.push(lines[i++]);
      tableNo++;
      out.push(makeTable(block, { meta: tableNo === 1 }));
      out.push(new Paragraph({ spacing: { before: 0, after: 120 }, children: [] }));
      if (tableNo === 1) out.push("__TOC__");
      continue;
    }

    if ((m = /^!\[([^\]]*)\]\(([^)]+)\)$/.exec(line.trim()))) {
      // keep a figure with its caption, but do not chain consecutive figures onto one page
      let j = i + 1;
      while (j < lines.length && !lines[j].trim()) j++;
      out.push(image(m[2], m[1], j < lines.length && lines[j].startsWith("**그림")));
      i++;
      continue;
    }

    if (/^- /.test(line) || /^[0-9]+\. /.test(line)) {
      const ordered = /^[0-9]+\. /.test(line);
      listNo++;
      while (i < lines.length && (ordered ? /^[0-9]+\. /.test(lines[i]) : /^- /.test(lines[i]))) {
        const text = lines[i].replace(ordered ? /^[0-9]+\. / : /^- /, "");
        out.push(new Paragraph({
          numbering: ordered ? { reference: "numbers", level: 0, instance: listNo } : { reference: "bullets", level: 0 },
          spacing: { before: 0, after: 60 },
          children: inline(text),
        }));
        i++;
      }
      out.push(new Paragraph({ spacing: { before: 0, after: 60 }, children: [] }));
      continue;
    }

    const para = [];                                    // paragraph: join until a blank or block start
    while (i < lines.length && lines[i].trim() && !/^(#|\||```|- |[0-9]+\. |!\[)/.test(lines[i])) para.push(lines[i++].trim());
    const text = para.join(" ");
    if (text.startsWith("**그림")) {
      out.push(new Paragraph({ style: "Caption", children: inline(text, { size: 18, color: MUTED }) }));
    } else if (/^\*\*[^*]+\*\*$/.test(text)) {
      out.push(new Paragraph({ keepNext: true, spacing: { before: 200, after: 80 }, children: inline(text) }));
    } else {
      out.push(new Paragraph({ children: inline(text) }));
    }
  }

  // static contents list with internal links (renders without a field update)
  const tocBlock = [new Paragraph({ spacing: { before: 240, after: 80 }, children: [new TextRun({ text: "목차", bold: true, size: 22 })] }),
    ...toc.map((t) => new Paragraph({ spacing: { before: 0, after: 40 }, indent: { left: 200 },
      children: [new InternalHyperlink({ anchor: t.id, children: [new TextRun({ text: t.text, size: 19, color: INK })] })] }))];
  const children = out.flatMap((b) => (b === "__TOC__" ? tocBlock : [b]));
  return { title, children };
}

// ---------- document -----------------------------------------------------------------------------
const { title, children } = build(fs.readFileSync(SRC, "utf8"));

const doc = new Document({
  title, creator: "S1 report builder", description: "S1 전이 후보 검출 방법별 특성 보고서",
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: INK }, paragraph: { spacing: { after: 100, line: 300 } } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 34, bold: true, color: INK },
        paragraph: { spacing: { before: 0, after: 280, line: 360 } } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 28, bold: true, color: INK },
        paragraph: { spacing: { before: 440, after: 160 }, keepNext: true, outlineLevel: 0,
                     border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: INK, space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 23, bold: true, color: INK },
        paragraph: { spacing: { before: 320, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Caption", name: "Caption", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 18, color: MUTED },
        paragraph: { spacing: { before: 40, after: 200, line: 270 } } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] },
      { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 400, hanging: 300 } } } }] },
    ],
  },
  sections: [{
    properties: { page: { size: { width: PAGE_W, height: 16838 },
                          margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN, header: 560, footer: 560 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [new TextRun({ text: title, size: 15, color: MUTED })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], size: 16, color: MUTED })] })] }) },
    children,
  }],
});

// Word adds extra space between Hangul and Latin letters/digits by default ("Dataset 에", "32 편");
// turn it off in the document defaults so the text reads as written. docx-js has no option for autoSpaceDE.
async function noAsianAutoSpace(buf) {
  const zip = await JSZip.loadAsync(buf);
  const xml = await zip.file("word/styles.xml").async("string");
  const fixed = xml.replace("<w:pPrDefault><w:pPr>",
                            '<w:pPrDefault><w:pPr><w:autoSpaceDE w:val="0"/><w:autoSpaceDN w:val="0"/>');
  if (fixed === xml) throw new Error("pPrDefault not found in styles.xml");
  zip.file("word/styles.xml", fixed);
  return zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" });
}

Packer.toBuffer(doc).then(noAsianAutoSpace).then((buf) => {
  fs.writeFileSync(OUT, buf);
  console.log("wrote", OUT, (buf.length / 1e6).toFixed(1), "MB");
});
