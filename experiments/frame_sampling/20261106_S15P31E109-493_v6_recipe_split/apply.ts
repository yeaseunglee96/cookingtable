// -493: copy of -470 apply.ts — any annotator's labels_*.csv, and near_any (any human label boundary). -470: copy of -432 apply.ts (paths, v6 action field, cooking share). npx tsx apply.ts <runs/<arm>>  (run from apps/cooking_app): the app's own code on each reading → app_steps.json + results.json
// Compared with the app's current split (exampleSteps) and, for description only, 진미리's human labels
// (Dataset/annotations/sha256-<key>/labels_진미리.csv; action-level, not recipe-level, so this is not a score).
import fs from "node:fs";
import path from "node:path";
import { cookingShare, stepsFromReading } from "../../../apps/cooking_app/src/lib/readsteps";
import { exampleSteps } from "../../../apps/cooking_app/src/lib/domain";

const RUN = process.argv[2];
const ROOT = "C:/Users/SSAFY/Desktop/자율 프로젝트/S15P31E109";
const TOL = 5;

function humanRows(key: string): { s: number; label: string }[] {
  const dir = path.join(ROOT, "Dataset/annotations", `sha256-${key}`);
  if (!fs.existsSync(dir)) return [];
  const f = fs.readdirSync(dir).filter((x) => /^labels_.+\.csv$/.test(x)).sort()[0];
  if (!f) return [];
  return fs.readFileSync(path.join(dir, f), "utf8").replace(/^\uFEFF/, "").trim().split(/\r?\n/).slice(1).map((l) => {
    const m = l.match(/^([\d.]+),([\d.]+),(.*)$/)!; return { s: +m[1], label: m[3].replace(/"/g, "").toLowerCase() };
  });
}
// every human segment boundary (start of each labelled segment after the first): does not depend on how labels are worded
function humanAll(key: string): number[] { return humanRows(key).slice(1).map((r) => r.s); }
function human(key: string): number[] {
  const rows = humanRows(key);
  // a boundary where the food being handled changes: "Adding X" ↔ "Cooking X" pairs are the same step
  const noun = (l: string) => l.replace(/^(adding|cooking|leaving to cook|mixing|pressing|heating|preheating|turning (on|off))\s*/, "").trim();
  const out: number[] = [];
  rows.forEach((r, i) => { if (i && noun(r.label) && noun(r.label) !== noun(rows[i - 1].label)) out.push(r.s); });
  return out;
}
const near = (a: number[], b: number[]) => (a.length ? a.filter((x) => b.some((y) => Math.abs(x - y) <= TOL)).length / a.length : null);

const results: any[] = [];
for (const key of fs.readdirSync(RUN).filter((d) => fs.existsSync(path.join(RUN, d, "recipe.json")))) {
  const r = JSON.parse(fs.readFileSync(path.join(RUN, key, "recipe.json"), "utf8"));
  const labels = JSON.parse(fs.readFileSync(path.join(RUN, key, "labels.json"), "utf8"));
  // -470: v6 rows carry "action" (free words) instead of "verb"; the app reads r.verb, so pass the words through as they are.
  // Food-verb rules (key frame, cooking share) then see no dictionary verb: that loss is part of what is measured.
  for (const l of labels) if (l.verb == null && l.action != null) l.verb = String(l.action);
  const read = stepsFromReading(labels, r.steps, r.n, r.steps_ko?.length ? r.steps_ko : undefined);
  const plain = exampleSteps(r.n);
  const h = human(key);
  const starts = (st: { start: number }[]) => st.slice(1).map((s) => s.start);
  const row = {
    key, dish: r.dish, seconds: r.n, raw_steps: r.steps.length, ok: read.ok, reason: read.ok ? "" : read.reason,
    read_steps: read.ok ? read.steps.map((s) => ({ label: s.label, start: s.start, end: s.end, key: s.key })) : [],
    plain_steps: plain.map((s) => ({ label: s.label, start: Math.round(s.start), end: Math.round(s.end) })),
    // share of step starts that land within ±5 s of a human change of food (description only)
    near_human: { read: read.ok ? near(starts(read.steps), h) : null, plain: near(starts(plain), h), human_changes: h.length },
    near_any: { read: read.ok ? near(starts(read.steps), humanAll(key)) : null, plain: near(starts(plain), humanAll(key)), human_boundaries: humanAll(key).length },
    cooking_share: +cookingShare(labels).toFixed(3),
    calls: r.calls.length, tokens: r.calls.reduce((a: number, c: any) => a + (c.usage?.total_tokens || 0), 0),
    agy_s: Math.round(r.calls.reduce((a: number, c: any) => a + (c.agy_s || 0), 0)),
  };
  fs.writeFileSync(path.join(RUN, key, "app_steps.json"), JSON.stringify(row, null, 1));
  results.push(row);
}
const ok = results.filter((x) => x.ok);
const mean = (xs: (number | null)[]) => { const v = xs.filter((x): x is number => x != null); return v.length ? +(v.reduce((a, b) => a + b, 0) / v.length).toFixed(3) : null; };
const summary = {
  videos: results.length, trusted: ok.length, fell_back: results.filter((x) => !x.ok).map((x) => [x.key, x.reason]),
  near_human_mean: { read: mean(ok.map((x) => x.near_human.read)), plain_same_videos: mean(ok.map((x) => x.near_human.plain)) },
  calls: results.reduce((a, x) => a + x.calls, 0), tokens: results.reduce((a, x) => a + x.tokens, 0), agy_seconds: results.reduce((a, x) => a + x.agy_s, 0),
};
fs.writeFileSync(path.join(RUN, "results.json"), JSON.stringify({ summary, results }, null, 1));
console.log(JSON.stringify(summary, null, 1));
for (const x of results) console.log(x.key, x.dish, x.ok ? x.read_steps.map((s: any) => `${s.start}-${s.end} ${s.label}@${s.key}`).join(" | ") : `기존 방식 (${x.reason})`);
