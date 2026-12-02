// Markdown subset used by team reports -> a flat list of blocks shared by the Word and HTML renderers.
//
// Blocks: title, h2, h3, p, caption, list {ordered, items:[{level, text}]}, table {head, rows, meta},
//         image {src, alt}, code {lang, lines}, rule.
// Inline text stays as markdown; inline() splits it into **bold**, `code` and [link](url) tokens.
// HTML comments (<!-- -->) are dropped, so template guidance never reaches the output.
"use strict";

const CAPTION = /^\*\*(그림|표|Figure|Table)\s*[0-9A-Z]/;

function splitRow(line) {
  const cells = [];
  let cur = "", code = false;
  const s = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "`") code = !code;
    if (ch === "\\" && s[i + 1] === "|") { cur += "|"; i++; continue; }
    if (ch === "|" && !code) { cells.push(cur.trim()); cur = ""; continue; }
    cur += ch;
  }
  cells.push(cur.trim());
  return cells;
}

function parse(md) {
  const text = md.replace(/\r\n/g, "\n").replace(/<!--[\s\S]*?-->/g, "");
  const lines = text.split("\n");
  const blocks = [];
  let i = 0;
  const isStart = (l) => /^(#{1,3} |\||```|\s*[-*] |\s*[0-9]+\. |!\[|---+\s*$)/.test(l);

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    if (line.startsWith("```")) {
      const lang = line.slice(3).trim();
      const body = [];
      for (i++; i < lines.length && !lines[i].startsWith("```"); i++) body.push(lines[i]);
      i++;
      blocks.push({ type: "code", lang, lines: body });
      continue;
    }

    let m;
    if ((m = /^(#{1,3}) (.*)$/.exec(line))) {
      const t = m[2].trim();
      blocks.push({ type: m[1].length === 1 ? "title" : m[1].length === 2 ? "h2" : "h3", text: t });
      i++;
      continue;
    }

    if (/^---+\s*$/.test(line)) { blocks.push({ type: "rule" }); i++; continue; }

    if (line.trim().startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(lines[i++]);
      const head = splitRow(rows[0]);
      const body = rows.slice(1).filter((r) => !/^\s*\|?\s*:?-{2,}/.test(r)).map(splitRow);
      const align = rows[1] ? splitRow(rows[1]).map((c) => (/^-+:$/.test(c) ? "right" : /^:-+:$/.test(c) ? "center" : "left")) : [];
      // metadata block: the first two-column table right after the title, headed 항목|내용
      const prev = blocks[blocks.length - 1];
      const meta = head.length === 2 && /^항목$/.test(head[0]) && (!prev || prev.type === "title");
      blocks.push({ type: "table", head, rows: body, align, meta });
      continue;
    }

    if ((m = /^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)\s*$/.exec(line.trim()))) {
      blocks.push({ type: "image", alt: m[1], src: m[2] });
      i++;
      continue;
    }

    if (/^\s*([-*]|[0-9]+\.) /.test(line)) {
      const ordered = /^\s*[0-9]+\. /.test(line);
      const items = [];
      while (i < lines.length) {
        const l = lines[i];
        const im = /^(\s*)([-*]|[0-9]+\.) (.*)$/.exec(l);
        if (im) {
          const indent = im[1].replace(/\t/g, "    ").length;
          const lvl = indent < 2 ? 0 : indent < 6 ? 1 : 2;      // 2-4 spaces = level 1, 6+ = level 2
          items.push({ level: lvl, ordered: /[0-9]/.test(im[2]), text: im[3].trim() });
          i++;
        } else if (l.trim() && /^\s{2,}/.test(l) && items.length) {
          items[items.length - 1].text += " " + l.trim();       // wrapped continuation line
          i++;
        } else break;
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }

    const para = [];
    while (i < lines.length && lines[i].trim() && !isStart(lines[i])) para.push(lines[i++].trim());
    if (!para.length) { i++; continue; }
    const t = para.join(" ");
    blocks.push({ type: CAPTION.test(t) ? "caption" : "p", text: t });
  }
  return blocks;
}

// inline tokens: [{kind:'text'|'bold'|'code'|'link', text, href}]; bold may contain code or links
function inline(s) {
  const out = [];
  const re = /(\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\))/g;
  let last = 0, m;
  while ((m = re.exec(s))) {
    if (m.index > last) out.push({ kind: "text", text: s.slice(last, m.index) });
    if (m[2] !== undefined) out.push(...inline(m[2]).map((t) => ({ ...t, bold: true })));
    else if (m[3] !== undefined) out.push({ kind: "code", text: m[3] });
    else out.push({ kind: "link", text: m[4], href: m[5] });
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push({ kind: "text", text: s.slice(last) });
  return out;
}

const plain = (s) => inline(s).map((t) => t.text).join("");
const NUMERIC = /^[−+\-]?[0-9][0-9.,:/ %±()초분장개pP×→\-−]*$/;   // ':' keeps m:ss times on one line

module.exports = { parse, inline, plain, NUMERIC };
