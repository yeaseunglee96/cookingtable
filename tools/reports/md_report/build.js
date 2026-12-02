#!/usr/bin/env node
// Markdown report -> Word (.docx) and/or self-contained HTML, written next to the source by default.
//
//   cd tools/reports/md_report && npm install          (once)
//   node tools/reports/md_report/build.js <report.md> [--docx] [--html] [--out-dir DIR] [--header TEXT] [--rules v2.1|v2|none] [--theme P|R|A]
//
// Before writing, the manuscript is checked against the content rules (check.js, default v2.1) and the
// problems are printed; the build still runs. Use check.js --strict to fail instead.
//
// Without --docx/--html HTML is written. Image paths resolve from the Markdown file's folder; for Word an
// .svg reference uses its .png twin (benchmark_style.save writes both). Design P is the default (user decision
// 2026-10-26); --theme A reproduces reports built before that.
"use strict";
const fs = require("fs");
const path = require("path");
const { parse } = require("./parse");

function args(argv) {
  const o = { files: [], docx: false, html: false, outDir: null, header: null, rules: "v2.1", theme: "P", motion: true };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--docx") o.docx = true;
    else if (a === "--html") o.html = true;
    else if (a === "--out-dir") o.outDir = argv[++i];
    else if (a === "--header") o.header = argv[++i];
    else if (a === "--rules") o.rules = argv[++i];
    else if (a === "--theme") o.theme = argv[++i];
    else if (a === "--static") o.motion = false;
    else if (a === "-h" || a === "--help") o.help = true;
    else o.files.push(a);
  }
  if (!o.docx && !o.html) o.html = true;
  return o;
}

async function main() {
  const o = args(process.argv.slice(2));
  if (o.help || !o.files.length) {
    console.log("usage: node build.js <report.md> [--docx] [--html] [--out-dir DIR] [--header TEXT] [--rules v2.1|v2|none] [--theme P|R|A]");
    process.exit(o.help ? 0 : 2);
  }
  let warnings = 0;
  const warn = (m) => { warnings++; console.warn("warning:", m); };
  for (const f of o.files) {
    const src = path.resolve(f);
    const baseDir = path.dirname(src);
    const outDir = o.outDir ? path.resolve(o.outDir) : baseDir;
    fs.mkdirSync(outDir, { recursive: true });
    const stem = path.join(outDir, path.basename(src).replace(/\.md$/i, ""));
    const md = fs.readFileSync(src, "utf8");
    if (o.rules !== "none") require("./check").report(src, o.rules);
    const blocks = parse(md);
    if (o.html) console.log("wrote", require("./to_html").toHtml(blocks, { baseDir, outFile: stem + ".html", warn, theme: o.theme, motion: o.motion }));
    if (o.docx) console.log("wrote", await require("./to_docx").toDocx(blocks, { baseDir, outFile: stem + ".docx", header: o.header, theme: ["P", "R"].includes(o.theme) ? "A" : o.theme }));
  }
  if (warnings) console.warn(`${warnings} warning(s)`);
}

main().catch((e) => { console.error(e); process.exit(1); });
