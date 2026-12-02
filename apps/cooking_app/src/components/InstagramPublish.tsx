// "인스타그램에 올리기" (S15P31E109-401): the SNS screen posts a carousel, the short screens post a reel.
// S15P31E109-870: the carousel is the cards the server drew in the style's own design (the same ones the card tab shows: serverCardsFor shares the drawing);
// only when the server cannot make them are the step photos posted as before.
// One Instagram link (Meta's unified login) on the server; this only asks to connect and to post.
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Text, View } from "react-native";
import { svcConfig } from "../lib/appsvc";
import { connectInstagram, instagramStatus, postInstagramCarousel, postInstagramReel, postInstagramStory, renderShort, type InstagramStatus } from "../lib/publish";
import { isGatewayHiccup, retryGateway } from "../lib/gatewayretry";
import { INSTA_AGAIN, instaNotice, instaTarget } from "../lib/publishnotice";
import { dropServerCards, postServerCards, serverCardsFor, type ServerCards } from "../lib/servercards";
import type { Tone } from "../lib/style";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import { useConfirmSheet } from "./ConfirmSheet";
import { ActionCell } from "./ShareSheet";
import { Button } from "./ui";

type St = InstagramStatus["instagram"];
// -938: a 502 the server itself sent (JSON) is Instagram refusing; one from the gateway (not JSON) means our server was restarting
const failMsg = (code?: number, gateway = false) =>
  gateway ? "서버가 다시 켜지는 중이라 올리지 못했어요. 1분쯤 뒤 다시 해 주세요"
  : code === 415 ? "인스타그램은 MP4 영상만 받아요. 휴대폰 앱에서 숏폼을 만들어 올려 주세요"
  : code === 502 ? "인스타그램이 받지 않았어요. 잠시 뒤 다시 해 주세요"
  : "올리지 못했어요. 잠시 뒤 다시 해 주세요";
const WAIT_MSG = "서버가 잠시 다시 켜지는 중이에요. 기다렸다가 다시 보낼게요…";

// S15P31E109-983 (v3 시안): `compact` = 공유 화면의 아이콘 줄 한 칸('인스타 릴스'). 누르면 지금처럼 연결·확인·올리기를 하고, 결과는 알림으로 알린다
export function InstagramPublish({ rec, caption, reel, story, tone = "retro", onMsg, compact }: {
  rec: Rec; caption: string; onMsg: (t: string) => void; tone?: Tone; compact?: boolean;
  reel?: { mediaId?: string; video?: { uri: string; mime: string; name: string } | null };   // set: post a reel, unset: the photo carousel
  story?: { mediaId?: string; video?: { uri: string; mime: string; name: string } | null; photo?: string };   // set: also offer a story
}) {
  const router = useRouter();
  const [st, setSt] = useState<St | null>(null);
  const [sheet, ask] = useConfirmSheet();
  const [busy, setBusy] = useState(false);
  const [making, setMaking] = useState(false);   // the server is drawing the cards (usually already done: the card tab asked first)
  const [done, setDone] = useState("");
  const [storyDone, setStoryDone] = useState("");
  useEffect(() => { svcConfig().then((c) => (c.enabled && c.registered ? instagramStatus().then((r) => setSt(r.instagram)) : null)).catch(() => setSt(null)); }, []);
  if (!st || !st.available) return null;
  const photos = Math.min(10, rec.steps.filter((x) => x.thumb).length);
  const ready = reel ? !!(reel.mediaId || reel.video) : photos > 0;
  // -769: the link ends in about 60 days: say so from 7 days before, and once it has ended; "다시 연결" connects again right here
  const note = instaNotice(st);
  // S15P31E109-959: a link saved without an account name (account "") is called "내 인스타그램" in the lines and questions below, not left blank before "에"
  async function reconnect() { if (await connectInstagram().catch(() => false)) instagramStatus().then((r) => setSt(r.instagram), () => {}); }

  // a card the server no longer has (404: it removes a person's cards from an hour ago when they draw again): draw them again once and post once more
  async function postCards(first: ServerCards): Promise<{ url: string }> {
    try { return await postServerCards(rec, caption, first); }
    catch (e) {
      if ((e as { status?: number }).status !== 404) throw e;
      dropServerCards(rec);
      return postServerCards(rec, caption, await serverCardsFor(rec, tone));
    }
  }

  // cur: the status to act on (right after connecting, the fresh one: setSt has not re-rendered yet)
  async function go(cur: St = st!) {
    if (!cur.connected) {
      if (!(await ask({ title: "인스타그램을 연결할까요?", body: "내 인스타그램 프로페셔널 계정에 올리려면\n한 번만 허락해 주세요.", confirm: "인스타그램 연결", tone: "brand", icon: "logo-instagram" }))) return;
      if (!(await connectInstagram().catch(() => false))) return;
      const fresh = await instagramStatus().then((r) => r.instagram, () => null);
      if (!fresh) return;
      setSt(fresh);
      // -938: go on to post right away; before, the first tap only connected and the person had to tap again
      if (fresh.connected) await go(fresh);
      return;
    }
    if (!ready) { onMsg(reel ? "숏폼이 다 만들어지면 올릴 수 있어요" : "단계 사진이 있어야 올릴 수 있어요"); return; }
    // a browser that recorded WebM: Instagram only takes MP4, so the server makes the short from the step photos instead
    let mediaId = reel?.mediaId;
    if (reel?.video && !mediaId && !reel.video.mime.includes("mp4")) {
      onMsg("인스타그램용 MP4 숏폼을 만드는 중이에요…");
      try { mediaId = (await renderShort(rec, tone)).media_id; } catch { onMsg(failMsg(415)); return; }
    }
    // the carousel: the cards the server drew (a drawing the card tab already asked for is reused); without them the step photos go as before
    let cards: ServerCards | null = null;
    if (!reel) {
      setMaking(true);
      try { cards = await serverCardsFor(rec, tone); } catch { cards = null; } finally { setMaking(false); }
    }
    const what = reel ? "릴스로" : cards ? `카드 ${cards.count}장 캐러셀로` : `사진 ${photos}장 캐러셀로`;
    const plain = !reel && !cards ? "\n카드를 만들지 못해 단계 사진을 그대로 올려요." : "";
    if (!(await ask({ title: "인스타그램에 올릴까요?", body: `${instaTarget(cur)}에 ${what} 바로 공개돼요.${plain}\n얼굴·목소리·집 안이 보이지 않는지 확인했나요?`, confirm: "올리기", tone: "brand", icon: "logo-instagram" }))) return;
    setBusy(true);
    try {
      const r = await retryGateway(
        () => reel ? postInstagramReel(rec, caption, mediaId ? { mediaId } : { video: reel.video || undefined }) : cards ? postCards(cards) : postInstagramCarousel(rec, caption),
        () => onMsg(WAIT_MSG));
      setDone(r.url);
      onMsg("인스타그램에 올렸어요");
    } catch (e) {
      const code = (e as { status?: number }).status;
      if (code === 428) { setSt({ ...cur, connected: false, expired: true }); onMsg("인스타그램 연결이 끝났어요. 다시 연결해 주세요"); }
      else onMsg(failMsg(code, isGatewayHiccup(e)));
    } finally { setBusy(false); }
  }

  async function goStory() {
    if (!st!.connected) return go();
    const src = story!;
    if (!src.mediaId && !src.video && !src.photo) { onMsg("숏폼이 다 만들어지면 올릴 수 있어요"); return; }
    let storyMedia = src.mediaId;
    if (src.video && !storyMedia && !src.video.mime.includes("mp4")) {
      onMsg("인스타그램용 MP4 숏폼을 만드는 중이에요…");
      try { storyMedia = (await renderShort(rec, tone)).media_id; } catch { onMsg(failMsg(415)); return; }
    }
    if (!(await ask({ title: "스토리로 올릴까요?", body: `${instaTarget(st)} 스토리에 바로 올라가고 24시간 뒤 사라져요.${src.photo ? "\n완성 사진 위에 요리 이름과 스타일 장식이 들어가요." : ""}`, confirm: "올리기", tone: "brand", icon: "logo-instagram" }))) return;
    setBusy(true);
    try {
      const r = await retryGateway(() => postInstagramStory(rec, tone, storyMedia ? { mediaId: storyMedia } : { video: src.video || undefined, photo: src.photo }), () => onMsg(WAIT_MSG));
      setStoryDone(r.url); onMsg("인스타그램 스토리에 올렸어요");
    } catch (e) {
      const code = (e as { status?: number }).status;
      if (code === 428) { setSt({ ...st!, connected: false, expired: true }); onMsg("인스타그램 연결이 끝났어요. 다시 연결해 주세요"); }
      else onMsg(failMsg(code, isGatewayHiccup(e)));
    } finally { setBusy(false); }
  }

  if (compact) return (
    <>
      <ActionCell icon="logo-instagram" label={busy ? "올리는 중…" : making ? "만드는 중…" : reel ? "인스타 릴스" : "인스타 카드"} disabled={busy || making} onPress={() => go()}
        a11y={st.connected ? `${instaTarget(st)}에 ${reel ? "릴스로" : "카드로"} 올리기` : "인스타그램 연결하고 올리기"} />
      {sheet}
    </>
  );
  return (
    <View style={[s.card, { gap: 8 }]}>
      <Text style={{ fontWeight: "700", color: C.ink }}>{reel ? "인스타그램 릴스로 올리기" : "인스타그램에 카드로 올리기"}</Text>
      <Text style={s.small}>{st.connected ? `${instaTarget(st)}에 올라가요.${reel ? " 영상 처리에 30초쯤 걸려요." : ""}` : note.kind === "expired" ? `${note.text}. 다시 연결하면 올릴 수 있어요.` : "처음 한 번 인스타그램 연결이 필요해요."}</Text>
      {note.kind === "soon" ? <Text style={[s.small, { color: C.brand }]}>{note.text} · <Text style={{ fontWeight: "700" }} onPress={reconnect} accessibilityRole="button">{INSTA_AGAIN} ›</Text></Text> : null}
      <Button title={busy ? "올리는 중…" : making ? "카드를 만드는 중이에요…" : st.connected ? "인스타그램에 올리기" : "인스타그램 연결하고 올리기"} icon="logo-instagram" disabled={busy || making} onPress={() => go()} />
      {done ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]} onPress={() => Linking.openURL(done)}>올라간 게시물 보기 ›</Text> : null}
      {story && st.connected ? <Button kind="ghost" title={busy ? "올리는 중…" : "스토리로 올리기"} icon="aperture-outline" disabled={busy} onPress={goStory} /> : null}
      {storyDone ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]} onPress={() => Linking.openURL(storyDone)}>올라간 스토리 보기 ›</Text> : null}
      {!st.connected ? <Text style={s.small} onPress={() => router.push("/settings")}>연결은 설정 › 자동 게시에서도 할 수 있어요</Text> : null}
      {sheet}
    </View>
  );
}
