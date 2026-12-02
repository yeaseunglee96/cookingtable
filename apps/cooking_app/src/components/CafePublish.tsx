// "카페에 바로 올리기" on the 카페 후기 tab (S15P31E109-391): one tap, a check sheet, then the post goes to the team cafe.
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Text, View } from "react-native";
import { svcConfig } from "../lib/appsvc";
import { cafePhotoCap, cafePhotoSteps } from "../lib/postdeco";
import { connectNaver, photoHere, postToCafe, publishStatus, type PublishStatus } from "../lib/publish";
import { C, s } from "../lib/theme";
import type { CafeBlock } from "../lib/domain";
import type { Rec } from "../lib/types";
import type { Tone } from "../lib/style";
import { useConfirmSheet } from "./ConfirmSheet";
import { Button } from "./ui";

export function CafePublish({ rec, title, blocks, tone, shortUrl, onMsg }: { rec: Rec; title: string; blocks: CafeBlock[]; tone?: Tone; shortUrl?: string; onMsg: (t: string) => void }) {
  const router = useRouter();
  const [sheet, ask] = useConfirmSheet();
  const [st, setSt] = useState<PublishStatus["naver"] | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  useEffect(() => { svcConfig().then((c) => (c.enabled && c.registered ? publishStatus().then((r) => setSt(r.naver)) : null)).catch(() => setSt(null)); }, []);
  if (!st || !st.available) return null;   // not logged in, or the server has no cafe set up

  async function go() {
    if (!st!.connected) {
      if (!(await ask({ title: "네이버를 연결할까요?", body: "카페에 내 네이버 아이디로 올리려면\n한 번만 허락해 주세요.", confirm: "네이버 연결", tone: "brand", icon: "link-outline" }))) return;
      if (await connectNaver().catch(() => false)) setSt({ ...st!, connected: true });
      return;
    }
    // -862: the same steps the post will carry photos for (the first ones with a photo on this phone, at most 6; 5 with a short)
    const n = cafePhotoSteps(blocks, (k) => photoHere(rec.steps[k]?.thumb), cafePhotoCap(shortUrl)).length;
    // -511: an older record whose step photos are gone from the phone still posts, as words only, and says so first
    const withPhotos = n ? `사진 ${n}장과 함께 올라가요.` : "이 휴대폰에 단계 사진이 없어서 글만 올라가요.";
    if (!(await ask({ title: "카페에 올릴까요?", body: `"${title}"\n${withPhotos}\n얼굴·목소리·집 안이 보이지 않는지 확인했나요?`, confirm: "올리기", tone: "brand", icon: "cloud-upload-outline" }))) return;
    setBusy(true);
    try {
      const r = await postToCafe(rec, title, blocks, tone, shortUrl);
      setDone(r.url);
      onMsg("카페에 올렸어요");
    } catch (e) {
      const code = (e as { status?: number }).status;
      if (code === 428) { setSt({ ...st!, connected: false }); onMsg("네이버 연결이 끝났어요. 다시 연결해 주세요"); }
      else if (code === 502) onMsg("네이버 카페가 글을 받지 않았어요. 잠시 뒤 다시 해 주세요");
      else onMsg(code === 413 ? "사진이 너무 커요. 사진 수를 줄여 주세요" : "카페에 올리지 못했어요. 잠시 뒤 다시 해 주세요");
    } finally { setBusy(false); }
  }

  return (
    <View style={[s.card, { gap: 8 }]}>
      <Text style={{ fontWeight: "700", color: C.ink }}>쿠킹테이블 카페에 바로 올리기</Text>
      <Text style={s.small}>{st.connected ? "내 네이버 아이디로 올라가요." : "처음 한 번 네이버 연결이 필요해요."}</Text>
      <Button title={busy ? "올리는 중…" : st.connected ? "카페에 바로 올리기" : "네이버 연결하고 올리기"} icon="cloud-upload-outline" disabled={busy} onPress={go} />
      {done ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]} onPress={() => Linking.openURL(done)}>올라간 글 보기 ›</Text> : null}
      {!st.connected ? <Text style={s.small} onPress={() => router.push("/settings")}>연결은 설정 › 자동 게시에서도 할 수 있어요</Text> : null}
      {sheet}
    </View>
  );
}
