// 앱의 판정 코드(readsteps.ts judgeReading)를 그대로 돌린다. npx tsx judge.ts <server.json> <app_outcome.json>  (apps/cooking_app에서)
// 서버 응답 → 앱이 보여 줄 결과(steps / not_cooking / unread)와 단계(이름·시작·끝·대표 시각)
import fs from "node:fs";
import { judgeReading, cookingShare, stepsFromReading } from "../../../apps/cooking_app/src/lib/readsteps";

const [src, dst] = process.argv.slice(2);
const r = JSON.parse(fs.readFileSync(src, "utf8"));
const out: any = { video: r.video, seconds: r.seconds, every: r.every, server_ok: r.ok, server_reason: r.reason };
if (r.every) {
  const res = judgeReading(r.readings ?? [], r.sent ?? 0, r.recipe, r.seconds, r.ko, r.every);
  out.outcome = res;
  out.cooking_share = +cookingShare(r.readings ?? []).toFixed(3);
  // for the R1 simulation (D9): what the app's own step rules give when the cooking-share gate is passed
  out.steps_if_cooking = r.recipe?.length ? stepsFromReading(r.readings ?? [], r.recipe, r.seconds, r.ko?.length ? r.ko : undefined, r.every)
                                          : { ok: false, reason: "no recipe", steps: [] };
} else {
  out.outcome = { kind: "unread", why: "long" };
}
fs.writeFileSync(dst, JSON.stringify(out, null, 1));
console.log(JSON.stringify({ kind: out.outcome.kind, why: out.outcome.why, steps: out.outcome.steps?.length }));
