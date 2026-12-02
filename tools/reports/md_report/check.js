#!/usr/bin/env node
// Checks a report manuscript against the team content rules (rules.json): required header rows, required
// sections, the "쉽게 말하면" lead, leftover [placeholders], and for v2.1 the fixed cause words and a
// repeat/range column in the results table. Problems are reported, nothing is changed.
//
//   node tools/reports/md_report/check.js <report.md> [--rules v2.1|v2] [--strict]   (default v2.1, adopted 2026-10-22)
//   (build.js runs the same check and prints warnings without stopping the build)
"use strict";
const fs = require("fs");
const path = require("path");
const { parse, plain } = require("./parse");

const RULES = JSON.parse(fs.readFileSync(path.join(__dirname, "rules.json"), "utf8"));
// compare names without spaces, numbering, parenthesised notes, markdown, the template's *해당 시* tag and [v2.1] marks
const norm = (s) => plain(s).replace(/\[v2\.1\]|해당 시|\*/g, "").replace(/\(.*?\)/g, "").replace(/^[0-9]+\.\s*/, "").replace(/\s+/g, "");

function check(md, version = "v2.1") {
  const rule = RULES[version];
  if (!rule) throw new Error(`unknown rules: ${version} (have ${Object.keys(RULES).filter((k) => !k.startsWith("_")).join(", ")})`);
  const blocks = parse(md);
  const problems = [];
  const add = (level, where, msg) => problems.push({ level, where, msg });

  // header table: the metadata block right after the title
  const meta = blocks.find((b) => b.type === "table" && b.meta);
  if (!meta) add("error", "머리 표", "제목 바로 아래 `항목 | 내용` 머리 표가 없습니다");
  const rows = meta ? meta.rows.map((r) => norm(r[0])) : [];
  for (const name of rule.header_required) if (meta && !rows.includes(norm(name))) add("error", "머리 표", `필수 칸 없음: ${name}`);
  const known = new Set([...rule.header_required, ...rule.header_optional].map(norm));
  for (const r of meta ? meta.rows : []) if (!known.has(norm(r[0]))) add("info", "머리 표", `양식에 없는 칸: ${plain(r[0])}`);
  for (const r of meta ? meta.rows : []) if (!plain(r[1] || "").trim()) add("error", "머리 표", `빈 칸: ${plain(r[0])} (해당 없으면 "해당 없음"/"미기록")`);

  // sections (## headings)
  const h2 = blocks.filter((b) => b.type === "h2").map((b) => norm(b.text));
  for (const name of rule.sections_required) if (!h2.some((h) => h === norm(name) || h.startsWith(norm(name)))) add("error", "절", `필수 절 없음: ${name}`);

  // summary lead
  const si = blocks.findIndex((b) => b.type === "h2" && norm(b.text) === norm("요약"));
  if (si >= 0) {
    const next = blocks.slice(si + 1).find((b) => b.type !== "h3");
    if (!next || !plain(next.text || "").startsWith(rule.summary_lead)) add("error", "요약", `요약 첫 문단이 "${rule.summary_lead}:"로 시작하지 않습니다`);
  }

  // leftover template placeholders: [대괄호] not followed by "(" (links) and not task boxes
  const texts = blocks.flatMap((b) => b.type === "table" ? [b.head, ...b.rows].flat()
    : b.type === "list" ? b.items.map((i) => i.text) : b.type === "code" ? [] : [b.text || ""]);
  const left = new Set();
  for (const t of texts) {
    const s = t.replace(/`[^`]*`/g, "");
    for (const m of s.matchAll(/\[([^\]\n]{1,60})\](?!\()/g)) if (!/^[ xX]?$/.test(m[1]) && m[1] !== "v2.1") left.add(m[0]);
  }
  for (const p of left) add("warn", "자리표시자", `양식 자리표시자가 남았습니다: ${p}`);

  // v2.1: cause words in the "무엇을 놓쳤나" table, repeat/range column in the results table
  const sectionTables = (name) => {
    const i = blocks.findIndex((b) => b.type === "h2" && norm(b.text).startsWith(norm(name)));
    if (i < 0) return [];
    const j = blocks.findIndex((b, k) => k > i && b.type === "h2");
    return blocks.slice(i + 1, j < 0 ? undefined : j).filter((b) => b.type === "table");
  };
  if (rule.cause_words) {
    const allowed = new Set(rule.cause_words.map(norm));
    for (const t of sectionTables("무엇을 놓쳤나")) {
      const c = t.head.findIndex((h) => norm(h).startsWith("원인분류"));
      if (c < 0) { add("warn", "무엇을 놓쳤나", "사례 표에 '원인 분류' 열이 없습니다"); continue; }
      for (const r of t.rows) if (r[c] && !allowed.has(norm(r[c]))) add("error", "무엇을 놓쳤나", `원인 분류 단어가 목록에 없습니다: "${plain(r[c])}" (허용: ${rule.cause_words.join(", ")})`);
    }
  }
  if (rule.result_repeat_column) {
    const tables = sectionTables("결과");
    if (tables.length && !tables.some((t) => t.head.some((h) => /반복/.test(plain(h))))) add("warn", "결과", "결과 표에 '반복 수 · 범위' 열이 없습니다");
  }
  return problems;
}

function report(file, version) {
  const problems = check(fs.readFileSync(file, "utf8"), version);
  const icon = { error: "✗", warn: "!", info: "·" };
  const n = (l) => problems.filter((p) => p.level === l).length;
  console.log(`${path.basename(file)} · 규칙 ${version} · 오류 ${n("error")} · 경고 ${n("warn")} · 참고 ${n("info")}`);
  for (const p of problems) console.log(`  ${icon[p.level]} [${p.where}] ${p.msg}`);
  return problems;
}

module.exports = { check, report };

if (require.main === module) {
  const argv = process.argv.slice(2);
  const ri = argv.indexOf("--rules");
  const version = ri >= 0 ? argv[ri + 1] : "v2.1";
  const files = argv.filter((a, i) => !a.startsWith("--") && !(ri >= 0 && i === ri + 1));
  if (!files.length) { console.log("usage: node check.js <report.md> [--rules v2.1|v2] [--strict]"); process.exit(2); }
  let errors = 0;
  for (const f of files) errors += report(f, version).filter((p) => p.level === "error").length;
  if (argv.includes("--strict") && errors) process.exit(1);
}
