// 개선 제안 판정(R1·R2·R3)을 앱 함수 위에 얹은 시험용 사본. 앱 코드는 고치지 않는다(제안만).
//   npx tsx judge_proposed.ts <server.json> <proposed_outcome.json>   (apps/cooking_app에서)
// R3 (D12): 장면 설명의 '먹는' 비율이 0.2 이상이면 먼저 not_cooking.
// R1 (D9) : 요리 비율에 "손은 안 대지만 음식이 익는 장면"(idle/none + 익는 낱말)을 더한다.
// R2 (D9) : 판독은 정상인데 단계가 1개로 묶이면 "읽지 못했어요" 대신 한 단계로 보여 준다(kind "steps", 단계 1개).
import fs from "node:fs";
import { cookingShare, seenOnly, stepsFromReading, cleanSteps, MIN_READ, MIN_COOKING, type Reading, type RecipeStep } from "../../../apps/cooking_app/src/lib/readsteps";

export const EAT = /\b(eat|eats|eating|ate|chew|bite|bites|biting|sip|sipping|drink|drinking|slurp|mouth|swallow|tast)/i;
export const COOKING_DESC = /\b(cook|simmer|boil|fry|fri|sizzl|bubbl|brown|bak|melt|steam|sear|grill|roast|toast)/i;
export const MIN_EAT = 0.2;
// R1 v2 (D15): ignore negated cooking words ("no cooking content") — -493's graphic control passed R1 v1 that way
export const NEGATED = /\b(no|not|without|nothing|never)\b[^.,;:]*/gi;   // negation scope: up to the next punctuation
export const cookingDesc = (d: string) => COOKING_DESC.test(String(d ?? "").replace(NEGATED, " "));

export function eatShare(rs: Reading[]): number {
  return rs.length ? rs.filter((r) => EAT.test(`${r.desc ?? ""} ${(r as any).raw_verb ?? r.verb ?? ""}`)).length / rs.length : 0;
}
export function cookingShareR1(rs: Reading[]): number {
  const base = cookingShare(rs) * rs.length;
  const extra = rs.filter((r) => (r.verb === "idle" || r.verb === "none") && cookingDesc(String(r.desc ?? ""))).length;
  return rs.length ? (base + extra) / rs.length : 0;
}

export function judgeProposed(readings: Reading[], frames: number, recipe: RecipeStep[] | undefined, seconds: number, ko?: string[], every = 3) {
  readings = seenOnly(readings);
  const covers = readings.length >= MIN_READ * frames;
  if (covers && eatShare(readings) >= MIN_EAT) return { kind: "not_cooking" as const, share: cookingShareR1(readings), rule: "R3" };
  if (covers && cookingShareR1(readings) < MIN_COOKING) return { kind: "not_cooking" as const, share: cookingShareR1(readings), rule: "R1" };
  if (!recipe?.length) return { kind: "unread" as const, why: "failed" };
  const out = stepsFromReading(readings, recipe, seconds, ko?.length ? ko : undefined, every);
  if (out.ok) return { kind: "steps" as const, steps: out.steps };
  if (out.reason === "single") {   // R2: one honest step instead of "could not read"
    const s = cleanSteps(recipe.map((x, i) => ({ ...x, step: ko?.[i] || x.step })), seconds);
    const label = s.sort((a, b) => (b.end - b.start) - (a.end - a.start))[0]?.step ?? "";
    return { kind: "steps" as const, steps: [{ label, start: 0, end: seconds, key: Math.floor(seconds / 2), edited: false, confirmed: false }], rule: "R2" };
  }
  return { kind: "unread" as const, why: "failed" };
}

if (process.argv[2]) {
  const [src, dst] = process.argv.slice(2);
  const r = JSON.parse(fs.readFileSync(src, "utf8"));
  const o = r.every ? judgeProposed(r.readings ?? [], r.sent ?? 0, r.recipe, r.seconds, r.ko, r.every) : { kind: "unread", why: "long" };
  const rs = seenOnly(r.readings ?? []);
  fs.writeFileSync(dst, JSON.stringify({ outcome: o, eat_share: +eatShare(rs).toFixed(3), cooking_share_r1: +cookingShareR1(rs).toFixed(3) }, null, 1));
  console.log(JSON.stringify({ kind: o.kind, rule: (o as any).rule, steps: (o as any).steps?.length }));
}
