// A record the team server has, as the phone keeps it when 기록 되살리기 brings it back (S15P31E109-351; state.tsx restore). It is the recipe only: the video
// stayed where it was. The steps are what GET /records answers, which is the person's LATEST saved revision of them (the server's `steps` is the newest
// step_revision, not the AI's first one), so a step the person renamed comes back with its new name. S15P31E109-972: and the recipe info (인분·난이도 …) the
// server kept for it (lib/infosync.ts) comes back too, marked as already on the server so it is not sent again.
// Kept out of state.tsx (React) so that the mapping is unit tested (tests/restoreedits972.test.ts).
import type { ServerRecord } from "./appsvc";
import { restoredInfo } from "./infosync";
import type { Rec } from "./types";

export function restoredRec(r: ServerRecord, me?: string): Rec {
  return {
    id: r.client_id, dish: r.dish, date: r.recorded_on, duration: Number(r.duration_s), train: r.train, mark: r.share_mark, mime: "video/mp4",
    steps: r.steps.map((x) => ({ label: x.label, start: Number(x.start_s), end: Number(x.end_s), wrong: !!x.wrong, edited: !!x.edited, confirmed: !!x.confirmed })),
    stepRev: r.step_revision, restored: true, evaluationCampaignId: r.evaluation_campaign_id ?? undefined, ...(me ? { ownerOf: me } : {}),
    ...restoredInfo(r.info),
  };
}
