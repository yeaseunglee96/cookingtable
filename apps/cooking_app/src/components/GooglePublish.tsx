// "블로그에 바로 올리기" and "YouTube에 올리기" on the share screens (S15P31E109-394): one Google link for both,
// a check sheet, then the post goes to the person's own Blogger blog or the short to their own channel (private first).
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Text, View } from "react-native";
import { svcConfig } from "../lib/appsvc";
import type { BlogDoc } from "../lib/domain";
import { connectGoogle, googleStatus, postOriginal, postServerShort, postShort, postToBlogger, type GoogleStatus } from "../lib/publish";
import { isYoutubeQuota, YOUTUBE_QUOTA_TEXT } from "../lib/publishnotice";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import type { BlogDesign } from "../lib/style";
import { useConfirmSheet } from "./ConfirmSheet";
import { Button, Chip } from "./ui";

type St = GoogleStatus["google"];

function useGoogle() {
  const [st, setSt] = useState<St | null>(null);
  useEffect(() => { svcConfig().then((c) => (c.enabled && c.registered ? googleStatus().then((r) => setSt(r.google)) : null)).catch(() => setSt(null)); }, []);
  return [st, setSt] as const;
}

const failMsg = (code?: number) =>
  code === 409 ? "이 구글 계정에 Blogger 블로그가 없어요. blogger.com에서 만든 뒤 다시 연결해 주세요"
  : code === 413 ? "파일이 너무 커요"
  : code === 502 ? "구글이 받지 않았어요. 잠시 뒤 다시 해 주세요"
  : "올리지 못했어요. 잠시 뒤 다시 해 주세요";

// -950 (QA 11/18): `options` (YouTube's 전체 공개 / 나만 보기) sit inside the card above its button; outside it they read as a setting of the next card
// S15P31E109-983 (v3 시안): `flat` = 공유 화면의 '할 일 하나'. 상자와 제목 없이 채운 버튼 하나와 그 밑 한 줄 안내만 둔다(연결 전에도 같은 이름의 버튼,
// 누르면 연결부터 묻는다). 화면에서 채운 버튼은 이것 하나다.
function Shell({ title, hint, st, busy, done, button, onPress, sheet, options, flat, flatTitle, icon = "cloud-upload-outline" }: { title: string; hint: string; st: St; busy: boolean; done: string; button: string; onPress: () => void; sheet: React.ReactNode; options?: React.ReactNode; flat?: boolean; flatTitle?: string; icon?: string }) {
  const router = useRouter();
  if (flat) return (
    <View style={{ gap: 8 }}>
      {st.connected ? options : null}
      <Button title={busy ? "올리는 중…" : flatTitle ?? button} icon={icon as never} disabled={busy} onPress={onPress} />
      <Text style={[s.small, { textAlign: "center" }]}>{st.connected ? hint : "처음 한 번 구글 연결이 필요해요"}</Text>
      {done ? <Text style={[s.small, { textAlign: "center", color: C.brand, fontWeight: "700" }]} onPress={() => Linking.openURL(done)}>올라간 곳 보기 ›</Text> : null}
      {sheet}
    </View>
  );
  return (
    <View style={[s.card, { gap: 8 }]}>
      <Text style={{ fontWeight: "700", color: C.ink }}>{title}</Text>
      <Text style={s.small}>{st.connected ? hint : "처음 한 번 구글 연결이 필요해요."}</Text>
      {st.connected ? options : null}
      <Button title={busy ? "올리는 중…" : st.connected ? button : "구글 연결하고 올리기"} icon="cloud-upload-outline" disabled={busy} onPress={onPress} />
      {done ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]} onPress={() => Linking.openURL(done)}>올라간 곳 보기 ›</Text> : null}
      {!st.connected ? <Text style={s.small} onPress={() => router.push("/settings")}>연결은 설정 › 자동 게시에서도 할 수 있어요</Text> : null}
      {sheet}
    </View>
  );
}

// -950 (QA 11/18): the in-app browser can report "dismiss" although Google said yes (the app was opened with the return link instead), so the
// connection is read again from the server after every try rather than trusted from the browser's answer
async function relink(setSt: (v: GoogleStatus["google"]) => void, st: GoogleStatus["google"]) {
  const ok = await connectGoogle().catch(() => false);
  try { setSt((await googleStatus()).google); } catch { if (ok) setSt({ ...st, connected: true }); }
}

// S15P31E109-978: the post goes out in the picked 블로그 스타일 (`design`, one of the ten of lib/blogdesign.ts), not in the short-form style
export function BlogPublish({ rec, doc, design, shortUrl, withVideo, onMsg, flat }: { rec: Rec; doc: BlogDoc; design?: BlogDesign; shortUrl?: string; withVideo?: boolean; onMsg: (t: string) => void; flat?: boolean }) {
  const [st, setSt] = useGoogle();
  const [sheet, ask] = useConfirmSheet();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  // S15P31E109-938 (QA 14:01): the card disappeared while the Google state was loading; keep its place and say why it cannot be used
  if (flat && (!st || !st.available)) return <Waiting title="블로그에 올리기" why={!st ? "구글 연결 상태를 확인하고 있어요…" : "지금은 블로그 올리기를 쓸 수 없어요. 잠시 후 다시 열어 주세요."} />;
  if (!st) return <View style={[s.card, { gap: 4 }]}><Text style={s.h2}>내 블로그에 바로 올리기</Text><Text style={s.small}>구글 연결 상태를 확인하고 있어요…</Text></View>;
  if (!st.available) return <View style={[s.card, { gap: 4 }]}><Text style={s.h2}>내 블로그에 바로 올리기</Text><Text style={s.small}>지금은 블로그 올리기를 쓸 수 없어요. 잠시 후 다시 열어 주세요.</Text></View>;

  async function go() {
    if (!st!.connected) {
      if (!(await ask({ title: "구글을 연결할까요?", body: "내 Blogger 블로그와 YouTube 채널에 올리려면\n한 번만 허락해 주세요.", confirm: "구글 연결", tone: "brand", icon: "link-outline" }))) return;
      await relink(setSt, st!);
      return;
    }
    const n = Math.min(10, doc.steps.filter((_, i) => rec.steps[i]?.thumb).length);
    if (!(await ask({ title: "블로그에 올릴까요?", body: `"${doc.title}"\n사진 ${n}장${shortUrl ? "과 숏폼 영상" : ""}과 함께 바로 공개돼요.${withVideo ? "\n요리 영상 전체가 소리까지 그대로 내 YouTube에 '일부 공개'로 올라가 글 맨 위에 들어가요." : ""}\n얼굴·목소리·집 안이 보이지 않는지 확인했나요?`, confirm: "올리기", tone: "brand", icon: "cloud-upload-outline" }))) return;
    setBusy(true);
    try {
      // -950: the whole video first (the server's original → my YouTube, unlisted), then the post that embeds it
      let videoUrl = "";
      if (withVideo) {
        onMsg("요리 영상을 YouTube에 올리고 있어요. 몇 분 걸릴 수 있어요");
        try { videoUrl = (await postOriginal(rec, doc.title, `${doc.title} 요리 영상 전체`)).url; }
        catch (e) {
          const code = (e as { status?: number }).status;
          if (code === 428) throw e;
          const why = code === 404 ? "서버에 이 기록의 원본 영상이 없어요." : isYoutubeQuota(e) ? YOUTUBE_QUOTA_TEXT : "YouTube가 영상을 받지 않았어요.";
          if (!(await ask({ title: "요리 영상을 올리지 못했어요", body: `${why}\n영상 없이 글만 올릴까요?`, confirm: "글만 올리기", tone: "brand", icon: "cloud-upload-outline" }))) return;
        }
      }
      setDone((await postToBlogger(rec, doc, design, shortUrl, videoUrl)).url);
      onMsg("블로그에 올렸어요");
    } catch (e) {
      const code = (e as { status?: number }).status;
      if (code === 428) { setSt({ ...st!, connected: false }); onMsg("구글 연결이 끝났어요. 다시 연결해 주세요"); }
      else onMsg(failMsg(code));
    } finally { setBusy(false); }
  }
  return <Shell title="내 블로그에 바로 올리기" hint={`Blogger${st.blog_url ? ` (${st.blog_url.replace(/^https?:\/\//, "").replace(/\/$/, "")})` : ""}에 올라가요.`}
    st={st} busy={busy} done={done} button="블로그에 바로 올리기" onPress={go} sheet={sheet} flat={flat} flatTitle="블로그에 올리기" />;
}

// video: recorded in the browser (web), or mediaId: rendered on the server for the phone (S15P31E109-397)
// -546: forPost = the short goes into a blog/cafe post, so it must be watchable by others: "링크가 있는 사람" is picked first
export function ShortPublish({ rec, video, mediaId, title, caption, onMsg, onDone, forPost, flat }: { rec: Rec; video: { uri: string; mime: string; name: string } | null; mediaId?: string; title: string; caption: string; onMsg: (t: string) => void; onDone?: (url: string, privacy: string) => void; forPost?: boolean; flat?: boolean }) {
  const [st, setSt] = useGoogle();
  const [sheet, ask] = useConfirmSheet();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  // S15P31E109-938 (QA 4회차): 전체 공개를 맨 위에, "링크가 있는 사람"은 뺐다. 블로그 글에 넣을 숏폼은 전체 공개로 올린다
  const [privacy, setPrivacy] = useState<"private" | "public">("public");   // S15P31E109-938 (장효준 11/17): 전체 공개가 기본, 나만 보기는 고를 수 있다
  if (flat && (!st || !st.available)) return <Waiting title="YouTube Shorts에 올리기" why={!st ? "구글 연결 상태를 확인하고 있어요…" : "지금은 YouTube 올리기를 쓸 수 없어요. 잠시 후 다시 열어 주세요."} />;
  if (!st || !st.available) return null;
  const PRIV = { private: "나만 보기", public: "전체 공개" } as const;

  async function go() {
    if (!st!.connected) {
      if (!(await ask({ title: "구글을 연결할까요?", body: "내 YouTube 채널에 올리려면\n한 번만 허락해 주세요.", confirm: "구글 연결", tone: "brand", icon: "link-outline" }))) return;
      await relink(setSt, st!);
      return;
    }
    if (!video && !mediaId) { onMsg("숏폼이 다 만들어지면 올릴 수 있어요"); return; }
    if (!(await ask({ title: "YouTube에 올릴까요?", body: `"${title}"
${PRIV[privacy]}로 올라가요.
YouTube 스튜디오에서 언제든 바꿀 수 있어요.`, confirm: "올리기", tone: "brand", icon: "logo-youtube" }))) return;
    setBusy(true);
    try {
      const r = mediaId ? await postServerShort(rec, mediaId, title, caption, privacy) : await postShort(rec, video!, title, caption, privacy);
      setDone(r.url);
      onDone?.(r.url, privacy);
      onMsg(`YouTube에 ${PRIV[privacy]}로 올렸어요`);
    } catch (e) {
      const code = (e as { status?: number }).status;
      if (code === 428) { setSt({ ...st!, connected: false }); onMsg("구글 연결이 끝났어요. 다시 연결해 주세요"); }
      else onMsg(isYoutubeQuota(e) ? YOUTUBE_QUOTA_TEXT : failMsg(code));   // -769: today's YouTube upload quota is used up (about 6 uploads a day)
    } finally { setBusy(false); }
  }
  return (
    <Shell title="YouTube Shorts에 올리기" hint={`내 채널에 ${PRIV[privacy]}로 올라가요.`} st={st} busy={busy} done={done} button="YouTube에 올리기" onPress={go} sheet={sheet}
      flat={flat} flatTitle="YouTube Shorts에 올리기" icon="logo-youtube"
      options={<View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
        {(["public", "private"] as const).map((k) => <Chip key={k} label={PRIV[k]} on={privacy === k} onPress={() => setPrivacy(k)} />)}
      </View>} />
  );
}

// flat 모양에서 구글 상태를 아직 모르거나 쓸 수 없을 때: 버튼 자리를 지키되 눌리지 않고, 이유를 밑에 적는다(S15P31E109-938: 자리가 사라지면 안 된다)
function Waiting({ title, why }: { title: string; why: string }) {
  return (
    <View style={{ gap: 8 }}>
      <Button title={title} icon="cloud-upload-outline" disabled onPress={() => {}} />
      <Text style={[s.small, { textAlign: "center" }]}>{why}</Text>
    </View>
  );
}
