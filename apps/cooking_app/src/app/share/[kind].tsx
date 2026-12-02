// 공유 결과물: the post as it will look on each channel, plus copy / share-sheet actions.
// The app never posts by itself; the user pastes or picks an app from the share sheet.
import * as Clipboard from "expo-clipboard";
import * as Sharing from "expo-sharing";
import { File, Paths } from "expo-file-system";
import * as MediaLibrary from "expo-media-library/legacy";
import { reportError } from "../../lib/appsvc";
import type { Rec } from "../../lib/types";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { goBack } from "../../lib/nav";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppState, Platform, Pressable, ScrollView, Share, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Player } from "../../components/Player";
import { Loading } from "../../components/Loading";
import { Missing } from "../../components/Missing";
import { CafePublish } from "../../components/CafePublish";
import { ContentFeedback } from "../../components/ContentFeedback";
import { CafePreview } from "../../components/PostPreview";
import { SnsCards } from "../../components/SnsCards";
import { BackBar, Button, Chip, Icon, toast, Toggle } from "../../components/ui";
import { blog, cafe, coverThumb, mmss, SHARE_BLOCK_TEXT, shareBlock, sns } from "../../lib/domain";
import { BlogPublish, ShortPublish } from "../../components/GooglePublish";
import { InstagramPublish } from "../../components/InstagramPublish";
import { SHOW_INSTAGRAM_STORY, SHOWN_SHARE_KINDS, shownKind } from "../../lib/channels";
import { makeShort, shortSupported, type Short } from "../../lib/short";
import { DEFAULT_PREF, shortNote, VOICE_BOOK, VOICE_ROW_HINT, voiceField, voiceFor, voicesOf, withMine, withOn, withPick, type VoicePref } from "../../lib/shortvoice";
import { jobFor } from "../../lib/shortJob";
import { shortJobs, startShort, useShortJob } from "../../lib/shortJobStore";
import { useApp } from "../../lib/state";
import * as Store from "../../lib/store";
import { NOWHERE_TEXT, RESTORE_FAILED_TEXT, shortSourceNote } from "../../lib/originalcore";
import { restoreVideo, serverOriginal } from "../../lib/serveroriginal";
import { photoHere } from "../../lib/publish";
import { DEFAULT_BLOG_DESIGN, DEFAULT_STYLE, loadBlogDesign, loadStyle, saveBlogDesign, saveStyle, toneOf, TONES, type BlogDesign, type ShareStyle, type Tone } from "../../lib/style";
import { loadVoice, saveVoice } from "../../lib/voice";
import { C, s } from "../../lib/theme";
import { HScroll } from "../../components/HScroll";
import { shortInfo, StylePicker } from "../../components/StylePicker";
import { ActionCell, ActionRow, PickSheet, PickValue, Section, SettingRow } from "../../components/ShareSheet";
import { BlogStylePicker } from "../../components/BlogStylePicker";

// S15P31E109-889: all four stay defined, but only the kinds in lib/channels.ts (blog and the short) are offered as tabs or opened by a link
const TITLES: Record<string, string> = { blog: "블로그 글", sns: "SNS 카드", cafe: "카페 후기", video: "숏폼 영상" };
const NOTES: Record<string, string> = {
  blog: "글을 복사해 블로그에 붙이고, (사진 1)부터 순서대로 사진을 넣어 주세요.",
  sns: "카드 이미지를 저장해 순서대로 올리고 캡션을 붙여 주세요.",
  cafe: "글을 복사해 카페에 붙이고, (사진 1)부터 순서대로 아래 사진을 그 자리에 넣어 주세요.",
  // S15P31E109-967: the web keeps the film's own sound; the phone's short (made by the server) has only the 목소리 넣기 voice, which the old sentence did not say
  video: shortNote(Platform.OS === "web"),
};

// 9:16 short, made in the browser (web build); phones get it from the server later
function ShortPanel({ recId, tone, onMsg, onUploaded, onCopy, onSend }: { recId: string; tone: Tone; onMsg: (t: string) => void; onUploaded?: (url: string, privacy: string) => void; onCopy?: () => void; onSend?: () => void }) {
  const { data } = useApp();
  const rec = data.records.find((r) => r.id === recId);
  const [status, setStatus] = useState("");
  const [short, setShort] = useState<Short | null>(null);
  const [fit, setFit] = useState<"contain" | "cover">("contain");
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!rec || !shortSupported()) return;
    let alive = true;
    let madeUri: string | null = null;
    setShort(null);
    setFailed(false);
    (async () => {
      setStatus("원본 영상을 불러오는 중…");
      // S15P31E109-938: not in this browser (a logout wiped it): the original kept on the server is fetched back once
      let uri: string | null;
      try { uri = await restoreVideo(rec.id, (line) => alive && setStatus(line)); }
      catch { if (alive) { setStatus(RESTORE_FAILED_TEXT); setFailed(true); } return; }
      if (!uri) { if (alive) { setStatus(NOWHERE_TEXT); setFailed(true); } return; }
      setStatus("숏폼을 만드는 중… (영상 길이만큼 걸려요)");
      let failure = "이 브라우저에서는 숏폼을 만들 수 없어요";
      // S15P31E109-537: a short that could not be made in the browser is reported with its record (it used to end as a nameless web.promise report)
      const out = await makeShort(rec, uri, (i, n) => alive && setStatus(`숏폼을 만드는 중… 단계 ${i}/${n}`), tone, fit).catch((e) => {
        if (String((e as Error)?.message ?? "").includes("소리를 허용")) failure = "화면을 눌러 소리를 허용한 뒤 다시 만들어 주세요.";
        reportError("short.web", String((e as Error)?.message ?? e), { feature: "short", recordId: rec.id });
        return null;
      });
      if (!alive) { if (out) URL.revokeObjectURL(out.uri); return; }
      madeUri = out?.uri ?? null;
      setShort(out);
      setStatus(out ? "" : failure);
      setFailed(!out);
    })();
    return () => { alive = false; if (madeUri) URL.revokeObjectURL(madeUri); };
  }, [rec?.id, tone, fit, attempt]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!shortSupported()) return rec ? <PhoneShort key={tone} rec={rec} tone={tone} onMsg={onMsg} onUploaded={onUploaded} onCopy={onCopy} onSend={onSend} /> : null;
  const save = () => {
    if (!short) return;
    const a = document.createElement("a");
    a.href = short.uri; a.download = short.name; a.click();
    onMsg(`${short.name} 저장했어요`);
  };
  return (
    <View style={{ gap: 10 }}>
      <Text style={s.small}>{fit === "contain" ? "화면 전체를 담아요. 원본의 검은 여백도 남을 수 있어요." : "화면을 꽉 채워요. 원본의 가장자리가 잘릴 수 있어요."}</Text>
      <Button small kind="ghost" disabled={!short} title={fit === "contain" ? "화면 꽉 채우기로 바꾸기" : "화면 전체 보기로 바꾸기"} onPress={() => setFit(fit === "contain" ? "cover" : "contain")} />
      {short ? <Player source={short.uri} muted={false} style={{ aspectRatio: 9 / 16, width: 260, alignSelf: "center", borderRadius: 16 }} /> : null}
      {status ? <Text style={[s.small, { textAlign: "center" }]}>{status}</Text> : null}
      {failed ? <Button title="다시 만들기" kind="ghost" onPress={() => setAttempt((n) => n + 1)} /> : null}
      <Button title="숏폼 저장" icon="download-outline" disabled={!short} onPress={save} />
      {rec ? <ShortPublish rec={rec} video={short} title={`${rec.dish} 요리 기록 #Shorts`} caption={sns(rec).text} onMsg={onMsg} onDone={onUploaded} forPost={!!onUploaded} /> : null}
      {rec ? <InstagramPublish rec={rec} caption={sns(rec, tone).text} reel={{ video: short }} story={SHOW_INSTAGRAM_STORY ? { video: short } : undefined} tone={tone} onMsg={onMsg} /> : null}
      {onCopy && onSend ? <ActionRow><ActionCell icon="copy-outline" label="캡션 복사" onPress={onCopy} /><ActionCell icon="share-outline" label="다른 앱으로" onPress={onSend} /></ActionRow> : null}
    </View>
  );
}

// 휴대폰 숏폼 (S15P31E109-397, 움직이는 영상·목소리 S15P31E109-534): the app takes a burst of real frames from the video for every
// step, the server makes the moving short in the style's design (with a voice reading the captions when it is on); play, save, send
// S15P31E109-885: making it no longer lives in this screen. The run, its progress and the finished short are in lib/shortJobStore.ts, so
// going back (or elsewhere) neither stops it nor loses it: the home card shows how far it is, and the phone says when it ends while the
// app is in the background. This panel shows the short of this record in this style: being made, finished, or failed.
// S15P31E109-983 (장효준 v3 시안): 만든 영상은 위 회전 카드의 그 스타일 자리에서 재생되므로 여기서는 다시 그리지 않는다. 이 패널은 위계의 ③④:
// '소리' 설정 묶음(목소리 넣기 · 목소리 › 바텀시트), 채운 버튼 하나(만들기 / 만든 뒤에는 YouTube Shorts에 올리기), 그 밑 아이콘 줄(인스타 릴스·기기에 저장·캡션 복사·다른 앱으로).
function PhoneShort({ rec, tone, onMsg, onUploaded, onCopy, onSend }: { rec: Rec; tone: Tone; onMsg: (t: string) => void; onUploaded?: (url: string, privacy: string) => void; onCopy?: () => void; onSend?: () => void }) {
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [saving, setSaving] = useState("");
  const [pref, setPref] = useState<VoicePref>(DEFAULT_PREF);
  const router = useRouter();
  const current = useShortJob();
  const mine = jobFor(current, rec.id, tone);
  const made = mine?.end?.kind === "done" ? mine.end.made : null;
  const voiceMsg = mine?.end?.kind === "done" ? mine.end.note : "";   // -769: why the short has no (or only some) voice; stays under the player
  const failed = mine?.end?.kind === "failed" ? mine.end.message : "";
  const making = !!mine && !mine.end;
  // one short at a time: another record's, or this record's in another style, is still being made
  const other = current && !current.end && !mine ? current : null;
  // 이 요리를 다른 스타일로 이미 만들었다: 지금 보는 카드는 미리보기이고, 버튼은 '이 스타일로 다시 만들기'
  const madeOther = current && current.recId === rec.id && current.end?.kind === "done" && !mine ? current : null;
  const busy = mine && !mine.end ? mine.detail || "준비하는 중…" : saving;
  // S15P31E109-938: say before the button is pressed when neither this phone nor the server has the video (the short is then made from
  // the step photos, or not at all). null = not known yet or offline: the press tries again (publish.renderShort fetches the original)
  const [onPhone, setOnPhone] = useState(true);
  const [onServer, setOnServer] = useState<boolean | null>(null);
  useEffect(() => {
    let alive = true;
    (async () => {
      const here = await Store.hasVideo(rec.id);
      if (!alive) return;
      setOnPhone(here);
      if (here) return;
      const o = await serverOriginal(rec.id).catch(() => null);
      if (alive) setOnServer(o ? o.state === "ready" : null);
    })();
    return () => { alive = false; };
  }, [rec.id, made]);
  const source = shortSourceNote({ onPhone, onServer, photos: rec.steps.some((x) => photoHere(x.thumb)) });
  // -551: read again when the 내 목소리 screen hands back (it turns "mine" on after an upload, or off with its toggle)
  useFocusEffect(useCallback(() => { loadVoice().then(setPref); }, []));
  // while this panel is open the end shows here (and its voice words as a toast); otherwise the end is told by a toast or the phone
  useEffect(() => shortJobs.watch(rec.id, tone), [rec.id, tone]);
  // looked at: the home card goes away. Only with the app on screen: an end that came while it was in the background is still news
  const endedId = mine?.end ? mine.id : null;
  useEffect(() => {
    if (!endedId) return;
    const look = () => { if (AppState.currentState === "active") shortJobs.seen(endedId); };
    look();
    const sub = AppState.addEventListener("change", look);
    return () => sub.remove();
  }, [endedId]);
  // a short made with another voice is another short: the picked one goes, the button to make it again comes back
  const change = (next: VoicePref) => { setPref(next); saveVoice(next); if (mine?.end) shortJobs.clear(mine.id); };
  async function make() {
    // S15P31E109-938 (시안 B안): no video on this phone but the server keeps the original: a screen of its own fetches it with a bar and
    // the time left, then starts this same short. Asked again at the press (a fetch that just ended put the video back)
    // -950: the server now cuts the short from its original itself, so the original is not fetched to the phone first (startShort tries the server
    // way and only falls back to the phone's pictures, fetching the video, when the server has no original)
    if (startShort(rec, tone, voiceField(pref, tone)) === "busy") onMsg("다른 숏폼을 아직 만들고 있어요. 끝난 뒤에 만들어 주세요");
  }
  async function save() {
    if (!made) return;
    const perm = await MediaLibrary.requestPermissionsAsync(true, ["photo"]);   // S15P31E109-686: photos only; audio is not declared
    if (!perm.granted) return onMsg("사진 보관함 저장을 허용해 주세요");
    setSaving("사진 보관함에 저장하는 중…");
    try {
      const f = await File.downloadFileAsync(made.url, new File(Paths.cache, `short_${made.media_id.slice(0, 8)}.mp4`), { idempotent: true });
      await MediaLibrary.saveToLibraryAsync(f.uri);
      onMsg("숏폼을 사진 보관함에 저장했어요");
    } catch { onMsg("저장하지 못했어요. 잠시 뒤 다시 해 주세요"); }
    finally { setSaving(""); }
  }
  if (!rec.steps.length) return <View style={[s.card, { alignItems: "center", paddingVertical: 24 }]}><Text style={[s.body, { textAlign: "center" }]}>단계가 있어야 숏폼을 만들 수 있어요.</Text></View>;
  const picked = voiceFor(pref, tone);
  const voiceName = pref.mine ? "내 목소리" : VOICE_BOOK[picked].name;
  const voiceHint = pref.mine ? "내가 올린 목소리로 읽어요" : `${VOICE_BOOK[picked].gender === "여" ? "여자" : "남자"} · ${VOICE_BOOK[picked].hint}`;
  const madeName = madeOther ? (TONES.find(([k]) => k === madeOther.tone)?.[1] ?? "다른 스타일") : "";
  const notes = [
    made ? { t: "가운데 카드가 만든 숏폼이에요. 눌러서 재생해 보세요.", strong: false } : null,
    madeOther && !made ? { t: `지금 카드는 미리보기예요 · 만든 숏폼은 '${madeName}'`, strong: true } : null,
    made && voiceMsg ? { t: voiceMsg, strong: true } : null,
    busy ? { t: busy, strong: false } : null,
    !made && !making && source ? { t: source.text, strong: true } : null,
    making ? { t: "다른 화면으로 가도 숏폼은 계속 만들어요. 진행 상황은 홈 위쪽 카드에서 볼 수 있고, 알림을 허용하면 끝났을 때 알려 드려요.", strong: false } : null,
    failed ? { t: failed, strong: true } : null,
    other ? { t: `${other.recId === rec.id ? "이 요리의 다른 스타일 숏폼을 만들고 있어요" : `${other.dish || "다른 요리"} 숏폼을 만들고 있어요`}. 끝난 뒤에 만들 수 있어요.`, strong: false } : null,
  ].filter(Boolean) as { t: string; strong: boolean }[];
  return (
    <View style={{ gap: 28 }}>
      {notes.length ? (
        <View style={{ gap: 6, marginTop: -16 }}>
          {notes.map((n, i) => <Text key={i} style={[s.small, { fontSize: 14, lineHeight: 20 }, n.strong && { color: C.brandInk, fontWeight: "700" }]} accessibilityRole={n.strong ? "alert" : undefined}>{n.t}</Text>)}
        </View>
      ) : null}
      <Section title="소리">
        <SettingRow label="목소리 넣기" hint={VOICE_ROW_HINT} right={<Toggle value={pref.on} onValueChange={(on) => change(withOn(pref, on))} disabled={!!busy} accessibilityLabel="목소리 넣기" />} />
        {/* -551: 내 목소리 opens its own screen (register, delete, on/off); a style's voice turns it off again */}
        {pref.on ? <SettingRow label="목소리" hint={voiceHint} right={<PickValue label="목소리" value={voiceName} disabled={!!busy} onPress={() => setVoiceOpen(true)} />} /> : null}
      </Section>
      <View>
        {made
          ? <ShortPublish flat rec={rec} video={null} mediaId={made.media_id} title={`${rec.dish} 요리 기록 #Shorts`} caption={sns(rec).text} onMsg={onMsg} onDone={onUploaded} forPost={!!onUploaded} />
          : (
            <View style={{ gap: 8 }}>
              <Button title={making ? "만드는 중…" : failed ? "다시 만들기" : madeOther ? "이 스타일로 다시 만들기" : "숏폼 만들기"} icon="film-outline" disabled={!!busy || !!other || !!source?.blocked} onPress={make} />
              <Text style={[s.small, { textAlign: "center" }]}>{madeOther ? "다시 만들면 1분쯤 걸려요" : "영상에서 단계마다 짧은 장면을 뽑아 움직이는 세로 숏폼을 만들어요"}</Text>
            </View>
          )}
        <ActionRow>
          {made ? <InstagramPublish compact rec={rec} caption={sns(rec, tone).text} reel={{ mediaId: made.media_id }} story={SHOW_INSTAGRAM_STORY ? { mediaId: made.media_id } : undefined} tone={tone} onMsg={onMsg} /> : null}
          {made ? <ActionCell icon="download-outline" label={saving ? "저장 중…" : "기기에 저장"} disabled={!!busy} onPress={save} /> : null}
          {onCopy ? <ActionCell icon="copy-outline" label="캡션 복사" onPress={onCopy} /> : null}
          {onSend ? <ActionCell icon="share-outline" label="다른 앱으로" onPress={onSend} /> : null}
        </ActionRow>
      </View>
      <PickSheet open={voiceOpen} title="목소리" value={pref.mine ? "mine" : picked} onClose={() => setVoiceOpen(false)}
        items={[{ key: "mine", name: "내 목소리", note: "내가 녹음한 목소리 · 등록·바꾸기 화면으로 가요" },
          ...voicesOf(tone).map((id) => ({ key: id, name: VOICE_BOOK[id].name, note: `${VOICE_BOOK[id].gender === "여" ? "여자" : "남자"} · ${VOICE_BOOK[id].hint}` }))]}
        onPick={(k) => { setVoiceOpen(false); if (k === "mine") router.push("/myvoice"); else change(withMine(withPick(pref, tone, k), false)); }} />
    </View>
  );
}

export default function ShareScreen() {
  const router = useRouter();
  const { kind: asked = "blog", id, tone: openTone } = useLocalSearchParams<{ kind: string; id: string; tone?: string }>();
  // S15P31E109-889: a link to a hidden kind (an old /share/cafe or /share/sns address) opens the blog tab instead
  const kind = shownKind(asked);
  const { data, ready } = useApp();
  const rec = data.records.find((r) => r.id === id);
  // -383: results show as a toast near the thumb, not as a line at the bottom of the long post preview
  const say = (text: string, tone?: "error") => toast(text, { tone });
  // 블로그에 영상도 함께 (S15P31E109-343): the whole cooking video and/or the 9:16 short go into the post as well
  const [withVideo, setWithVideo] = useState(false);
  const [withShort, setWithShort] = useState(false);
  // -546: the short uploaded to YouTube from this page (not private), so the blog/cafe post can carry it
  const [shortUrl, setShortUrl] = useState("");
  const tookShort = (url: string, privacy: string) => { if (privacy !== "private") setShortUrl(url); else say("나만 보기 영상은 글에 넣지 않아요. 링크가 있는 사람으로 올려 주세요"); };
  // 내 스타일 (S15P31E109-384, 747): one style for the short, the blog post, the SNS cards and caption and the cafe review; remembered for the next post
  // S15P31E109-885: the home card of a short opens this screen in the style that short was made in (the saved style may have changed since)
  const [style, setStyle] = useState<ShareStyle>(() => (openTone ? { tone: toneOf(openTone) } : DEFAULT_STYLE));
  useEffect(() => { loadStyle().then((saved) => setStyle(openTone ? { tone: toneOf(openTone) } : saved)); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const pick = (tone: Tone) => { const v = { tone }; setStyle(v); saveStyle(v); };
  // 블로그 스타일 (S15P31E109-978): the blog post's own look, one of ten designs, picked and remembered apart from the short-form style above
  // (the blog's words still follow the style's voice; only its look is the design). Nothing is drawn in a design until the saved one is read.
  const [design, setDesign] = useState<BlogDesign>(DEFAULT_BLOG_DESIGN);
  const [designReady, setDesignReady] = useState(false);
  useEffect(() => { let alive = true; loadBlogDesign().then((saved) => { if (alive) { setDesign(saved); setDesignReady(true); } }); return () => { alive = false; }; }, []);
  const pickDesign = (d: BlogDesign) => { setDesign(d); saveBlogDesign(d); };
  const [toneOpen, setToneOpen] = useState(false);
  // S15P31E109-983: the short made for this record (the one job the app keeps). Its style's card plays it in the rotating row (phones; the web makes its own)
  const current = useShortJob();
  const madeJob = rec && current && current.recId === rec.id && current.end?.kind === "done" ? current : null;
  const madeNow = madeJob && madeJob.end?.kind === "done" && Platform.OS !== "web" ? { tone: toneOf(madeJob.tone), url: madeJob.end.made.url } : null;
  const out = useMemo(() => {
    if (!rec) return null;
    const B = kind === "blog" ? blog(rec, style.tone) : null, F = kind === "cafe" ? cafe(rec, style.tone) : null;
    let text = (B || F || sns(rec, style.tone)).text;
    // where to drop the videos in the post: right under the title, like the (사진 N) marks
    const marks = kind === "blog" ? [withVideo && "(요리 영상)", withShort && "(숏폼 영상)"].filter(Boolean) : [];
    if (marks.length) { const at = text.indexOf("\n"); text = at < 0 ? `${text}\n\n${marks.join("\n")}` : `${text.slice(0, at)}\n\n${marks.join("\n")}${text.slice(at)}`; }
    return { B, F, text };
  }, [rec, kind, withVideo, withShort, style.tone]);
  // S15P31E109-557: the records load from storage after the first draw, so nothing is shown until they are in (ready); a link to a
  // record this device does not have (deleted, or made on another phone or browser) used to stay a blank white page
  // S15P31E109-888: and while the records are still being read, a spinner instead of the blank page
  if (!rec || !out) return ready ? <Missing title="기록을 찾을 수 없어요" body="지웠거나, 다른 기기에서 만든 기록일 수 있어요." toRecords /> : <Loading />;
  // -510: no blog/cafe/SNS text for a record that is not a recipe yet (no steps, one unnamed step, the old made-up split)
  const blocked = shareBlock(rec);
  if (blocked) {
    return (
      <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
        <View style={[s.page, { paddingTop: 12, flex: 1 }]}>
          <BackBar title="공유 글 만들기" onBack={() => goBack(router, { pathname: "/card", params: { id: rec.id } })} />
          <View style={[s.card, { alignItems: "center", gap: 10, paddingVertical: 28 }]}>
            <Icon name="alert-circle-outline" size={28} color={C.ink3} />
            <Text style={[s.body, { textAlign: "center" }]}>{SHARE_BLOCK_TEXT[blocked]}</Text>
          </View>
          <Button kind="ghost" title="레시피 카드로 돌아가기" onPress={() => goBack(router, { pathname: "/card", params: { id: rec.id } })} />
        </View>
      </SafeAreaView>
    );
  }
  const { B, F } = out;
  const photos = rec.steps.map((x) => x.thumb).filter(Boolean) as string[];

  // -983: the blog's paste hint ("(사진 1)부터…") used to sit on the page; it now comes with the copy toast
  const copy = async () => {
    await Clipboard.setStringAsync(out.text);
    if (kind === "blog") toast("글을 복사했어요", { sub: "붙인 뒤 (사진 1)부터 순서대로 사진을 넣어 주세요" });
    else say(kind === "video" ? "캡션을 복사했어요" : "글을 복사했어요");
  };
  const send = async () => { try { await Share.share({ message: out.text, title: rec.dish }); } catch { /* closed */ } };
  // the whole recording, as saved on this device: share sheet on the phone, a download on the web
  const shareVideo = async () => {
    // S15P31E109-938: a video a logout wiped from this device comes back from the server
    let uri: string | null;
    try { uri = await restoreVideo(rec.id, (line) => say(line)); } catch { return say(RESTORE_FAILED_TEXT, "error"); }
    if (!uri) return say("이 기기와 서버 모두에 원본 영상이 없어요", "error");
    if (Platform.OS !== "web" && (await Sharing.isAvailableAsync())) return Sharing.shareAsync(uri, { mimeType: rec.mime || "video/mp4" });
    const a = document.createElement("a");
    a.href = uri; a.download = `${rec.dish}.${(rec.mime || "").includes("webm") ? "webm" : "mp4"}`; a.click();
    say("요리 영상을 저장했어요");
  };
  // S15P31E109-983 (v3 시안: '단계 사진 저장' 한 칸): 단계 사진을 한꺼번에 사진 보관함에 저장한다. 서버 사진은 받아서 저장한다
  const savePhotos = async () => {
    if (Platform.OS === "web") return say("웹에서는 사진을 길게 눌러 저장해 주세요");
    const perm = await MediaLibrary.requestPermissionsAsync(true, ["photo"]);   // photos only; audio is not declared (S15P31E109-686)
    if (!perm.granted) return say("사진 보관함 저장을 허용해 주세요", "error");
    let n = 0;
    for (const [i, u] of photos.entries()) {
      try {
        let uri = u;
        if (/^https?:/.test(u)) uri = (await File.downloadFileAsync(u, new File(Paths.cache, `step_${rec.id.slice(0, 8)}_${i + 1}.jpg`), { idempotent: true })).uri;
        await MediaLibrary.saveToLibraryAsync(uri);
        n++;
      } catch { /* the next photo still goes */ }
    }
    if (n) say(`단계 사진 ${n}장을 사진 보관함에 저장했어요`);
    else say("사진을 저장하지 못했어요. 잠시 뒤 다시 해 주세요", "error");
  };

  // -378 (proposal A): one filled button — copy, which every channel needs, with the share sheet as the icon next to it.
  // S15P31E109-760 (제품 책임자, 갤럭시 S22): it was a bar pinned to the bottom (-419) that took room from the text; it is part of the page
  // now, right under the text it copies (video: under the video panel, which has no text of its own).
  const copyBlock = (
    <View style={{ gap: 8 }}>
      <Text style={[s.small, { textAlign: "center" }]}>{kind === "video" ? "캡션을 복사해 숏폼과 함께 올려요" : "복사해서 붙이고, 단계 사진은 아래에서 저장해요"}</Text>
      <View style={[s.row, { gap: 8 }]}>
        <Button title={kind === "video" ? "캡션 복사하기" : "글 복사하기"} icon="copy-outline" onPress={copy} style={{ flex: 1 }} />
        <Pressable onPress={send} accessibilityRole="button" accessibilityLabel="다른 앱으로 공유하기" style={({ pressed }) => [st.shareBtn, pressed && { opacity: 0.6 }]}>
          <Icon name="share-outline" size={22} color={C.ink} />
        </Pressable>
      </View>
    </View>
  );
  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <ScrollView contentContainerStyle={[s.page, { paddingTop: 12 }]}>
        {/* same back bar as the other screens (wireframe v2 13쪽, 진미리 뒤로가기 문구 통일) */}
        <BackBar title="공유 글 만들기" onBack={() => goBack(router, { pathname: "/card", params: { id: rec.id } })} />
        <HScroll gap={8}>
          {SHOWN_SHARE_KINDS.map((k) => <Chip key={k} label={TITLES[k]} on={k === kind} onPress={() => router.setParams({ kind: k })} />)}
        </HScroll>
        {/* -983: the blog's paste hint moved into the copy toast. 0.4.17 (c): on the phone the short's sound note is the 목소리 넣기 row's hint (VOICE_ROW_HINT);
            the web keeps it here (its short carries the film's own sound) */}
        {kind !== "blog" && (kind !== "video" || Platform.OS === "web") ? <Text style={s.small}>{NOTES[kind]}</Text> : null}

        {kind === "blog" ? (
          // S15P31E109-983 (장효준 v3 시안 2026-11-22): ① 회전 카드(고르기 = 미리보기) ② 이름·순번·막대 ③ 글 설정 ④ 채운 버튼 하나 + 아이콘 줄 ⑤ 의견 한 줄
          <View style={{ gap: 28 }}>
            {designReady && B ? <BlogStylePicker design={design} onPick={pickDesign} doc={B.doc} thumbs={rec.steps.map((x) => x.thumb)} /> : <Text style={s.small}>불러오는 중…</Text>}
            <Section title="글 설정">
              {/* the words of the post are still made in the short-form style's voice; it is picked here in a sheet */}
              <SettingRow label="말투" hint="숏폼 스타일과 함께 바뀌어요" right={<PickValue label="말투" value={TONES.find(([k]) => k === style.tone)?.[1] ?? ""} onPress={() => setToneOpen(true)} />} />
              <SettingRow label="요리 영상 통째로 넣기" hint={`${mmss(rec.duration)} · 내 YouTube에 일부 공개`} right={<Toggle value={withVideo} onValueChange={setWithVideo} accessibilityLabel="요리 영상 통째로 올리기" />} />
              {/* -950 (QA 11/18): Blogger takes no video file; 블로그에 올리기 sends the server's original to the person's YouTube (unlisted) and embeds it */}
              {withVideo ? (
                <View style={{ gap: 8, paddingBottom: 6 }}>
                  <Text style={s.small}>블로그에 올리면 찍은 영상 전체가 소리까지 그대로 내 YouTube에 일부 공개로 올라가 글 맨 위에 들어가요. 얼굴·목소리·집 안 소리를 확인해 주세요. 글을 복사해 쓸 때는 (요리 영상) 자리에 영상을 넣어 주세요.</Text>
                  <Button small kind="ghost" title="요리 영상 저장·공유" icon="film-outline" onPress={shareVideo} style={{ alignSelf: "flex-start" }} />
                </View>
              ) : null}
              <SettingRow label="숏폼 영상 넣기" hint="YouTube에 올리면 글 안에서 바로 재생돼요" right={<Toggle value={withShort} onValueChange={setWithShort} accessibilityLabel="숏폼 영상 올리기" />} />
              {withShort ? (
                <View style={{ gap: 8 }}>
                  {shortUrl ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]}>숏폼이 준비됐어요. 블로그에 올리면 함께 들어가요</Text>
                    : <Text style={s.small}>숏폼을 만들고 YouTube에 &quot;전체 공개&quot;로 올려 주세요.</Text>}
                  <ShortPanel recId={rec.id} tone={style.tone} onMsg={say} onUploaded={tookShort} />
                </View>
              ) : null}
            </Section>
            <View>
              {B && designReady ? <BlogPublish flat rec={rec} doc={B.doc} design={design} shortUrl={withShort ? shortUrl : ""} withVideo={withVideo} onMsg={say} /> : null}
              <ActionRow>
                <ActionCell icon="copy-outline" label="글 복사" onPress={copy} />
                <ActionCell icon="images-outline" label="단계 사진 저장" onPress={savePhotos} disabled={!photos.length} />
                <ActionCell icon="share-outline" label="다른 앱으로" onPress={send} a11y="다른 앱으로 공유하기" />
              </ActionRow>
            </View>
            <ContentFeedback flat rec={rec} kind={kind} made={{ tone: style.tone, theme: design }} />
            <PickSheet open={toneOpen} title="말투" value={style.tone} onClose={() => setToneOpen(false)}
              items={TONES.map(([k, n]) => ({ key: k, name: n, note: shortInfo(k) }))}
              onPick={(k) => { pick(toneOf(k)); setToneOpen(false); }} />
          </View>
        ) : kind === "video" ? (
          // S15P31E109-983: the short tab in the same order: 회전 카드(만든 숏폼은 그 스타일 자리에서 재생) → 소리 → 채운 버튼 하나 + 아이콘 줄 → 의견
          <View style={{ gap: 28 }}>
            {/* S15P31E109-747: the eight short designs, each with a small picture of its step card (drawn by the server) */}
            <StylePicker tone={style.tone} onPick={pick} made={madeNow} rec={rec} />
            <ShortPanel recId={rec.id} tone={style.tone} onMsg={say} onCopy={copy} onSend={send} />
            {madeNow || Platform.OS === "web" ? <ContentFeedback flat rec={rec} kind={kind} made={{ tone: style.tone }} /> : null}
          </View>
        ) : (
          <>
            <View style={st.style}>
              <Text style={st.styleLabel}>내 스타일</Text>
              <StylePicker tone={style.tone} onPick={pick} rec={rec} />
              <Text style={s.small}>스타일을 바꾸면 글·캡션·숏폼이 모두 그 스타일로 바뀌어요. 고른 스타일은 다음 글에도 그대로 써요.</Text>
            </View>
            {kind === "sns" ? (
              <>
                <SnsCards rec={rec} onMsg={say} tone={style.tone} />
                <InstagramPublish rec={rec} caption={sns(rec, style.tone).text} story={{ photo: coverThumb(rec) }} tone={style.tone} onMsg={say} />
                <View style={s.card}><Text style={{ fontWeight: "700" }}>캡션</Text><Text style={st.p}>{out.text}</Text></View>
                {copyBlock}
              </>
            ) : null}
            {F ? <CafePreview title={F.title} blocks={F.blocks} tone={style.tone} thumbs={rec.steps.map((x) => x.thumb)} /> : null}
            {F ? copyBlock : null}
            {F ? <CafePublish rec={rec} title={F.title} blocks={F.blocks} tone={style.tone} shortUrl={withShort ? shortUrl : ""} onMsg={say} /> : null}
            {F ? <ShortPanel recId={rec.id} tone={style.tone} onMsg={say} onUploaded={tookShort} /> : null}
            <ContentFeedback rec={rec} kind={kind} made={{ tone: style.tone }} />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  shareBtn: { width: 52, height: 52, borderRadius: 14, borderWidth: 1, borderColor: C.line, backgroundColor: C.card, alignItems: "center", justifyContent: "center" },
  style: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 16, padding: 14, gap: 8 },
  styleLabel: { fontSize: 14, fontWeight: "700", color: C.ink },
  p: { fontSize: 15, color: C.ink2, lineHeight: 24 },
  slide: { width: 300, aspectRatio: 4 / 5, borderRadius: 16, overflow: "hidden", backgroundColor: "#222" },
  shade: { ...StyleSheet.absoluteFill, backgroundColor: "rgba(0,0,0,.28)" },
  slideText: { position: "absolute", left: 18, right: 18, bottom: 18, gap: 4 },
  slideKicker: { color: "#fff", fontWeight: "700", fontSize: 13, opacity: 0.9 },
  slideTitle: { color: "#fff", fontWeight: "700", fontSize: 24 },
});
