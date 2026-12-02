// 샘플 영상으로 체험하기 (S15P31E109-325): run the whole flow on a team video before cooking anything.
// The result is marked sample, so it is never saved to the record book or sent anywhere.
// S15P31E109-912: the team videos are no longer inside the app; they are items of the server's 둘러보기 feed (login needed). The sample is one of
// them (lib/feedsvc.ts sampleFromFeed), so it needs a login and the internet now, and says so plainly when either is missing.
// On a phone the 360p copy is downloaded to the cache first: the analyze screen reads it like a gallery video, and the feed's signed address
// expires after 15 minutes. The web plays the same-site address directly.
import { File, Paths } from "expo-file-system";
import { useRouter } from "expo-router";
import { Platform } from "react-native";
import { toast } from "../components/ui";
import * as Auth from "./auth";
import { feedFailure } from "./explorelist";
import { sampleFromFeed } from "./feedsvc";
import { useApp } from "./state";
import { splitJobs } from "./splitJobStore";

let busy = false;

export function useTrySample() {
  const router = useRouter();
  const { setDraft, confirmReplaceDraft } = useApp();
  return async () => {
    if (busy) return;
    busy = true;
    try {
      if (!(await Auth.hasLogin().catch(() => false))) {
        toast("로그인하면 샘플 영상으로 체험할 수 있어요", { sub: "샘플 영상은 서버에 있어서 로그인과 인터넷 연결이 필요해요", tone: "error" });
        return;
      }
      let card;
      try { card = await sampleFromFeed(); } catch (e) {
        const f = feedFailure(e);
        toast(f.kind === "offline" ? "인터넷에 연결되어야 샘플 영상을 볼 수 있어요" : "샘플 영상을 불러오지 못했어요", { sub: f.hint, tone: "error" });
        return;
      }
      const v = card?.video;
      const url = v && typeof v === "object" ? v.uri : typeof v === "string" ? v : undefined;
      if (!card || !url) { toast("지금은 샘플 영상이 없어요", { sub: "잠시 뒤 다시 시도해 주세요", tone: "error" }); return; }
      // Watching the prepared chapters must not replace a live upload's draft,
      // reuse its single job slot or consume its eventual result.
      if (splitJobs.get()) {
        router.push({ pathname: "/watch/[key]", params: { key: card.key } });
        return;
      }
      let uri = url;
      if (Platform.OS !== "web") {
        toast("샘플 영상을 받는 중이에요");
        try {
          const cached = new File(Paths.cache, `sample_v2_${card.key}.mp4`);
          if (!cached.exists || cached.size <= 0) {
            const temp = new File(Paths.cache, `sample_v2_${card.key}.download.mp4`);
            if (temp.exists) temp.delete();
            const complete = await File.downloadFileAsync(url, temp, { idempotent: true });
            complete.move(cached);
          }
          uri = cached.uri;
        } catch {
          toast("샘플 영상을 받지 못했어요", { sub: "인터넷 연결을 확인한 뒤 다시 시도해 주세요", tone: "error" });
          return;
        }
      }
      if (!(await confirmReplaceDraft())) return;
      setDraft(null, uri);
      router.push({ pathname: "/analyze", params: { ms: String(card.duration * 1000), mime: "video/mp4", dish: card.dish, sample: card.key } });
    } finally { busy = false; }
  };
}
