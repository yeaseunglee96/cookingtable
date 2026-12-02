import { completeQuality, needsQuality } from "../lib/qualityRequired";
import { PAPER_TEST_MODE } from "../lib/paperTestPolicy";
import { RECRUITMENT_EVALUATION_MODE } from "../lib/recruitmentMode";
// 레시피 카드: recipe info the video cannot tell, consent for training (separate from sharing), save, then share.
import { useFocusEffect, useLocalSearchParams, useNavigation, useRouter } from "expo-router";
import { backToTab, goBack } from "../lib/nav";
import { cardBack } from "../lib/backplan";
import { useBackHandler } from "../lib/useBackHandler";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { CoverSheet } from "../components/CoverSheet";
import { Loading } from "../components/Loading";
import { Missing } from "../components/Missing";
import { keepIn, usePhoto } from "../components/Photo";
import { RenameSheet } from "../components/RenameSheet";
import { flushRatings, savedQuality } from "../lib/rating";
import { BackBar, Button, Chef, Icon, notify, toast, Toggle } from "../components/ui";
import { RecipeQuestions } from "../components/RecipeQuestions";
import { Section, SettingRow } from "../components/ShareSheet";
import { reportError } from "../lib/appsvc";
import { cardRankLine } from "../lib/ranking";
import { useWeekPlace } from "../lib/useplace";
import { nextGoal, weekDots } from "../lib/rewards";
import { coverThumb, dayLabel, emptyInfo, fixes, mmss, POINTS, SHARE_BLOCK_FIX, SHARE_BLOCK_TEXT, shareBlock as blockOf } from "../lib/domain";
import { useApp } from "../lib/state";
import { cardBase } from "../lib/cardpick";
import { followLine } from "../lib/followrec";
import { pickVideoAsset } from "../lib/pick";
import { canRepick, WRONG_VIDEO } from "../lib/repick";
import { fetchCashPoints, svcConfig, syncConsent } from "../lib/appsvc";
import { beforeDelete, FIRST_ASK_BODY, withdraw } from "../lib/delivery";
import { NO_VIDEO_NOTE } from "../lib/novideo";
import { RewardApply } from "../components/RewardApply";
import { FeedSwitch } from "../components/FeedSwitch";
import { failedGates, STATE_LABEL, won, type RewardsMe } from "../lib/cashpoints";
import { useCashPoints } from "../lib/usecash";
import * as Auth from "../lib/auth";
import { loginOffered, markLoginOffered } from "../lib/onboard";
import { SHOWN_SHARE_KINDS } from "../lib/channels";
import * as Store from "../lib/store";
import { setTrainDefault, trainDefault } from "../lib/trainpref";
import { saveDraftToMine } from "../lib/savedraft";
import { C, FONT, s } from "../lib/theme";
import type { Info, Rec } from "../lib/types";
import { KeyboardSafe } from "../components/KeyboardSafe";

// 0.4.17 (장효준 2026-11-22 "레시피 카드 정리도 이대로 가자", 시안 A): 단계(5개만, 모두 보기) → 더 채우기(레시피 정보 질문 카드 · 공개 설정 한 줄) → 맨 아래
// 채운 버튼 하나 '공유 글 만들기'. 블로그 글·숏폼 영상은 다음 화면 위 탭에서 고른다(그래서 이 화면의 형식별 타일 줄은 없어졌다). 지우기는 ⋯ 메뉴 안.
const STEPS_SHOWN = 5;

// -389: opening /card?id=… directly (a refresh, a shared link) sent people home, because the records were not loaded
// yet when the page first drew. Wait for them, and only then start the card, so its fields begin from the saved record
// (starting empty and filling in later would let the auto-save write the empty fields over the saved ones).
// -390 (컨설턴트: back from the share page went home): a card saved a moment ago may come back without its ?id
// (the address change and the move to the share page happen together), and its draft is gone by then, so it used to
// fall through to "nothing here → home". Remember the record saved on this visit and reopen it instead.
let lastSaved: string | null = null;
// S15P31E109-888: the record this screen is deleting right now (remove() below). The screen moves on by itself once it is deleted, so the moment
// between the record being gone and that move shows nothing; it used to send the person home first and on to 기록장 a moment later
let deletingHere: string | null = null;

// Nothing to show and no record asked for (a card address with no id, or the draft was cleared): home, once, and only if this screen is still the one in
// front a moment later. expo-router's <Redirect> replaced the screen at once and again on every redraw, so it also fired next to a move the person had
// just made (내 요리 찍기 clears the draft and opens the camera in the same press) and could send them home from the camera (S15P31E109-888).
function Away() {
  const router = useRouter();
  const navigation = useNavigation();
  useEffect(() => {
    const t = setTimeout(() => { if (navigation.isFocused()) router.replace("/"); }, 400);
    return () => clearTimeout(t);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

export default function Card() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { draft, data, ready } = useApp();
  // S15P31E109-763 (QA C-12): an id this phone does not have no longer falls back to the draft being made (cardpick.ts)
  const base = cardBase(id, data.records, draft, lastSaved);
  // S15P31E109-557: a card that was open and whose record is gone now may have been deleted from this screen; remove() below moves on to the
  // 내 요리 (기록장) by itself, so that case is not shown as "not found"
  const was = useRef(false);
  if (base) was.current = true;
  if (!base) {
    // the records are still being read from the phone: a spinner, not a blank page (S15P31E109-888)
    if (!ready) return <Loading />;
    // deleted from this very screen: remove() leaves for 기록장 itself, so there is nothing to show or to redirect to in between
    if (was.current && deletingHere && (!id || id === deletingHere)) return null;
    // /card?id=… for a record this device does not have (deleted, or made on another phone or browser), or one that vanished under an open card (deleted
    // on another phone, another account took over): say so instead of a silent trip home (S15P31E109-888: the second case used to go home by itself).
    // Without an id there is just nothing to show, so that goes home (Away).
    return id ? <Missing title="기록을 찾을 수 없어요" body="지웠거나, 다른 기기에서 만든 기록일 수 있어요." toRecords /> : <Away />;
  }
  return <CardBody key={base.id} />;
}

function CardBody() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { draft, draftUri, data, saveRecord, updateRecord, deleteRecord, setDraft, syncToService, repickPhotos } = useApp();
  const [sheet, ask, choose] = useConfirmSheet();
  const [renaming, setRenaming] = useState(false);
  const [stepsOpen, setStepsOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const [privacyOpen, setPrivacyOpen] = useState(false);
  // -392: right after saving, the draft is emptied a moment before the address gets ?id; in that moment the card found
  // nothing and sent people home (likely the 컨설턴트's "back went home"). The record just saved fills that gap.
  const saved = data.records.find((r) => r.id === (id || (!draft ? lastSaved : undefined)));
  const base = saved || draft;
  const [info, setInfo] = useState<Info>(base?.info || emptyInfo());
  // S15P31E109-923: every record is used for training (the server records it too); only the sample is not a record of mine
  const [train, setTrain] = useState(!base?.sample);
  const [mark, setMark] = useState(base?.mark ?? data.markDefault);
  const [done, setDone] = useState(!!saved);
  const [gain, setGain] = useState(0);
  // S15P31E109-733: the ranking line below the save notice. It used to rank the phone's score against the example players for everyone, signed in
  // or not, online or not. Now it is the server's rank, nothing rank-like while a signed-in phone cannot have it, and the examples only for a
  // phone that is not connected to the team server. Asked only once a save has shown the line, and again when the save to the server has
  // answered (`synced`): the server's rank counts the new record only then.
  const [synced, setSynced] = useState("");
  const place = useWeekPlace(data.records, gain > 0, synced);
  const [cover, setCover] = useState<number | undefined>(base?.cover);
  const [coverPhoto, setCoverPhoto] = useState<string | undefined>(base?.coverPhoto);
  // -692: a cover that arrives while the card is open (the team server's picture for a restored record) is taken into the card's own copy;
  // otherwise the automatic save below would write the old, empty value back over it
  const seenCover = useRef(base?.coverPhoto);
  useEffect(() => {
    if (saved && saved.coverPhoto !== seenCover.current) { seenCover.current = saved.coverPhoto; setCoverPhoto(saved.coverPhoto); }
  }, [saved?.coverPhoto]); // eslint-disable-line react-hooks/exhaustive-deps
  // -528: "AI가 나눈 단계, 맘에 드세요?" once, after the first save of steps the AI made. A rating needs the record on the
  // server (its step revision), so it waits on the phone and goes when the revision is here — now or the next time.
  const records = useRef(data.records);
  records.current = data.records;
  const recordOf = (rid: string) => records.current.find((r) => r.id === rid);
  useEffect(() => { flushRatings(recordOf).catch(() => 0); }, [saved?.stepRev]); // eslint-disable-line react-hooks/exhaustive-deps
  const [pickCover, setPickCover] = useState(false);
  // S15P31E109-696: a saved record with steps that have no photo (brought back from another phone, or its pictures were lost) can get them
  // made again from the original video. `work` is what the button says while it works ("" = idle).
  const [work, setWork] = useState("");
  const remaking = useRef(false);
  const lacksPhotos = useMemo(() => !!saved && canRepick(saved, Store.photoAlive), [saved?.steps, saved?.sample]); // eslint-disable-line react-hooks/exhaustive-deps
  // -385: a saved record keeps what you change as you change it (like editing a post), so leaving with the back
  // arrow no longer drops edits; the old "바꾼 내용 저장하기" button was easy to miss
  // S15P31E109-888: what is waiting for the timer is saved at once when the card is left (or covered by another screen). The timer alone dropped a
  // change made in the last half second before 뒤로, so 기록장 and home kept showing the old cover, switch or text
  const flush = useRef<(() => void) | null>(null);
  useEffect(() => {
    flush.current = null;
    if (!saved) return;
    const same = JSON.stringify(saved.info || emptyInfo()) === JSON.stringify(info) && saved.train === train && saved.mark === mark && saved.cover === cover && saved.coverPhoto === coverPhoto;
    if (same) return;
    let done = false;
    const run = async () => {
      if (done) return;
      done = true; flush.current = null;
      await updateRecord(saved.id, { info, train, mark, cover, coverPhoto });
      if (!RECRUITMENT_EVALUATION_MODE && saved.train !== train) svcConfig().then((c) => { if (c.enabled) syncConsent({ ...saved, train }).catch(() => {}); });
      // S15P31E109-557: the server keeps the share mark with the record (PUT /records/{id} share_mark), so a changed switch is sent
      // again like a new dish name is. The recipe info and the cover are not part of that send (it adds a step revision there each time, so editing those does not
      // start one): they have calls of their own, which updateRecord above starts (state.sendInfos · sendCovers; S15P31E109-972: the info used to stay on this phone, so
      // logging out and in again brought the record back with an empty recipe card).
      if (saved.mark !== mark) syncToService(saved.id).catch(() => {});
    };
    flush.current = () => { void run(); };
    const t = setTimeout(run, 500);
    return () => clearTimeout(t);
  }, [saved, info, train, mark, cover, coverPhoto]); // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => () => { flush.current?.(); }, []));
  // -392: a second tap while the first save is still running joins it instead of saving again — two quick taps on
  // "내 요리에 저장하기" (기록장에 저장하기 before S15P31E109-892; or on a share channel, which saves first) used to add the points twice
  const inflight = useRef<Promise<boolean> | null>(null);
  const savedHere = useRef(false);
  // S15P31E109-964 (Galaxy S22, 0.4.11): the Android back key was not given to the card, so on a card saved a moment ago it only popped the card and landed on the
  // finished result screen, which went back again to the 영상 분석 상태 screen under it (a stale screen whose button offered the steps as if never checked). The key now
  // does what the arrow in the bar does (cardBack, S15P31E109-760): a card just saved from a draft goes home in one step. Any other card keeps the usual back.
  useBackHandler(() => {
    if (cardBack({ justSaved: savedHere.current, canGoBack: router.canGoBack() }) !== "home") return false;
    backToTab(router, "/");
    return true;
  });
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState(false);   // S15P31E109-888: 지우는 중 (a record with a video on the server asks the server first)
  const [offerLogin, setOfferLogin] = useState(false);   // -412: the one-time login offer after the first save
  // -510: the reward server's view of this record (null while rewards are off or not connected: the block stays hidden)
  const loadedCash = useCashPoints();
  const [cash, setCash] = useState<RewardsMe | null>(null);
  useEffect(() => { setCash(loadedCash); }, [loadedCash]);
  const mine = saved && cash ? (cash.submissions.find((x) => x.client_id === saved.id && x.state !== "screened_out") ?? cash.submissions.find((x) => x.client_id === saved.id)) : undefined;
  if (!base) return <Away />;
  const rec: Rec = { ...base, info, train, mark, cover, coverPhoto };
  async function chooseCover(choice: { step: number } | { uri: string }) {
    setPickCover(false);
    if ("step" in choice) { setCover(choice.step); setCoverPhoto(undefined); toast("표지 사진을 바꿨어요"); return; }
    try { setCoverPhoto(await Store.putCoverPhoto(rec.id, choice.uri)); toast("표지 사진을 바꿨어요"); }
    catch { toast("사진을 불러오지 못했어요", { tone: "error" }); }
  }
  // S15P31E109-696: pick the original video; its length has to match this record's (repick.ts), then the steps without a photo get one.
  // The video is only read: it is not saved with the record. The answer says what to tell the person.
  async function remake() {
    if (!saved || remaking.current) return;
    remaking.current = true;
    try {
      const v = await pickVideoAsset();
      if (!v) return;   // nothing picked, or not a usable video (pickVideoAsset has said why)
      setWork("영상 확인하는 중…");
      const out = await repickPhotos(saved.id, v, (done, total) => setWork(`사진 만드는 중 ${done}/${total}`));
      if (out.kind === "made") toast(`사진 ${out.made}장을 다시 만들었어요`);
      else if (out.kind === "different") toast(WRONG_VIDEO, { sub: `기록은 ${mmss(out.recorded)}, 고른 영상은 ${mmss(out.picked)}이에요`, tone: "error" });
      else if (out.kind === "unreadable") toast("영상 길이를 읽지 못했어요", { sub: "다른 영상을 골라 주세요", tone: "error" });
      else if (out.kind === "none") toast("사진을 만들지 못했어요", { sub: "영상을 다시 골라 주세요", tone: "error" });
      // "unsaved": the phone could not write them, and the save has already said so
    } catch {
      // nothing here may leave the card hanging; no file name or error text is sent, only that it failed
      reportError("card.repick", "photos from video failed");
      toast("사진을 만들지 못했어요", { sub: "영상을 다시 골라 주세요", tone: "error" });
    } finally {
      remaking.current = false;
      setWork("");
    }
  }

  function save(): Promise<boolean> {
    if (!inflight.current) {
      setSaving(true);
      inflight.current = saveOnce().finally(() => { inflight.current = null; setSaving(false); });
    }
    return inflight.current;
  }
  async function saveOnce() {
    if (saved) {
      await updateRecord(rec.id, { info, train, mark, cover, coverPhoto });
      if (!RECRUITMENT_EVALUATION_MODE && (await svcConfig()).enabled) syncConsent(rec).catch(() => {});
      if (saved.mark !== mark) syncToService(rec.id).catch(() => {});   // S15P31E109-557: the switch changed and its timer has not run yet
      return true;
    }
    if (!draftUri) return false;
    if (needsQuality(rec) && !completeQuality(await savedQuality(rec))) {
      notify("평가가 필요해요", "결과 화면에서 구간 품질과 라벨링 품질을 저장한 뒤 기록을 완성해 주세요.");
      return false;
    }
    // S15P31E109-923: no question at the first save any more: every record is used for training.
    // S15P31E109-938: the same save as 마치기 on the review screen (lib/savedraft.ts): video, points, record, draft cleared, server queue
    const out = await saveDraftToMine(rec, draftUri, records.current, {
      putVideo: Store.putVideo, deleteVideo: Store.deleteVideo, saveRecord, updateRecord, syncToService,
      clearDraft: () => setDraft(null, null),
    });
    if (out.kind === "failed") {
      if (out.reason === "video") { reportError("card.save", "putVideo failed"); notify("저장 실패", "저장 공간이 부족할 수 있어요. 확인하고 다시 시도해 주세요."); }
      return false;
    }
    if (out.kind === "saved") setGain(out.gain);
    lastSaved = rec.id;
    savedHere.current = true;   // saved from a draft on this visit: the review screen behind this card is finished (see the back arrow)
    setDone(true);
    // also keep the record and its confirmed steps on the team app service when connected (never blocks the phone)
    out.synced.then(setSynced, () => {});
    router.setParams({ id: rec.id });
    return true;
  }
  // -385: delete from the record itself, like a post's menu (it used to be only in 설정 > 기록 관리)
  async function remove() {
    if (!saved || removing) return;
    if (!(await ask({ title: "이 기록을 지울까요?", body: "영상과 레시피 카드가 지워져요.\n같은 계정의 다른 휴대폰에서도 지워져요.\n지운 기록은 되돌릴 수 없어요.", confirm: "지우기", icon: "trash-outline" }))) return;
    setRemoving(true);
    try {
      // -562: a video of this record on the team server is taken back first (the server deletes it); without a connection the record stays
      const blocked = await beforeDelete(saved, syncConsent);
      if (blocked) { toast(blocked, { tone: "error" }); return; }
      flush.current = null;   // nothing more of this card is saved
      deletingHere = saved.id;   // Card (above) shows nothing while this screen leaves for 기록장 by itself
      await deleteRecord(saved.id);
    } finally { setRemoving(false); }
    toast("기록을 지웠어요");
    backToTab(router, "/me");
  }
  const share = async (kind: string) => { if (await save()) router.push({ pathname: "/share/[kind]", params: { kind, id: rec.id } }); };
  const menuDo = (f: () => void) => () => { setMenu(false); f(); };
  // -412: the first card saved with "내 요리에 저장하기" is when an account starts to matter (records, points, ranking),
  // so the login is offered then, once, instead of on the first screens. It sits under the "+P" banner rather than
  // leaving the card, so the reward moment and the share buttons stay. Saving through a share channel goes on to the
  // share page as before.
  async function saveAndOffer() {
    const first = !saved;
    if (!(await save()) || !first) return;
    // a moment after the "+100점" banner, so the reward is seen before the question covers it
    if (!Auth.loginSupported) return;
    if ((await Auth.accessToken().catch(() => null)) || (await loginOffered())) return;
    await markLoginOffered();
    setOfferLogin(true);
  }

  // -510: a record that is not a recipe yet (no steps, one unnamed step, the old made-up split) gets the reason instead of a share button that would write a
  // post about nothing. 0.4.17: one filled button at the very bottom; the first tab of the share screen is the blog, the short is the tab next to it
  const blocked = blockOf(rec);
  const firstKind = SHOWN_SHARE_KINDS[0] ?? "blog";
  const shareBlock = blocked ? (
    <View style={[s.card, { gap: 6 }]}>
      <Text style={s.h2}>공유하기</Text>
      <Text style={s.body}>{SHARE_BLOCK_TEXT[blocked]}</Text>
      {!done && blocked !== "example" ? <Text style={s.small}>{SHARE_BLOCK_FIX}</Text> : null}
    </View>
  ) : (
    <View style={{ gap: 6 }}>
      <Button kind={done ? undefined : "soft"} icon="share-social-outline" title="공유 글 만들기" onPress={() => share(firstKind)} disabled={saving} />
      <Text style={[s.small, { textAlign: "center" }]}>블로그 글 · 숏폼 영상 — 다음 화면 위 탭에서 골라요</Text>
    </View>
  );
  const canMenu = !!saved && !rec.sample;
  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <KeyboardSafe><ScrollView contentContainerStyle={[s.page, { paddingTop: 12 }]}>
        {/* S15P31E109-760: a card saved a moment ago from a draft goes home in one step; it used to go back to the finished result screen, which bounced to home and left two home screens behind */}
        <BackBar title="레시피 카드" onBack={() => { const to = cardBack({ justSaved: savedHere.current, canGoBack: router.canGoBack() }); if (to === "home") backToTab(router, "/"); else goBack(router, "/me"); }}
          right={<View style={[s.row, { gap: 2 }]}>
            {done ? (gain ? <Text style={{ color: C.green, fontWeight: "600" }}>저장했어요</Text> : null) : <Text style={s.small}>저장 전</Text>}
            {canMenu ? (
              <Pressable onPress={() => setMenu(true)} accessibilityRole="button" accessibilityLabel="더보기 메뉴" hitSlop={6} style={({ pressed }) => [st.rename, pressed && s.pressed]}>
                <Icon name="ellipsis-horizontal" size={22} color={C.ink} />
              </Pressable>
            ) : null}
          </View>} />{/* S15P31E109-938 (장효준 11/17): "고치면 바로 저장돼요"는 뺀다 */}
        {synced ? <Text style={[s.small, { textAlign: "right" }]}>{synced}</Text> : null}
        {/* brought back from the server: the recipe came back, the video did not (S15P31E109-360). S15P31E109-938: that is not always another phone (a logout
            wipes this phone's videos too, -936), so the note says only what is so */}
        {rec.restored ? <View style={st.restored}><Text style={{ color: C.brandInk, fontWeight: "700" }}>{NO_VIDEO_NOTE}</Text></View> : null}
        {/* S15P31E109-696: steps with no photo (a record brought back from another phone has none) can get them from the original video in the gallery */}
        {lacksPhotos ? (
          <View style={[s.card, { gap: 8 }]}>
            <Text style={s.body}>사진이 없는 단계가 있어요. 찍은 영상을 고르면 사진을 다시 만들어요.</Text>
            <Button kind="soft" icon="images-outline" title={work || "영상에서 사진 다시 만들기"} onPress={remake} disabled={!!work} />
            <Text style={s.small}>영상은 저장하지 않고, 사진만 만들어요.</Text>
          </View>
        ) : null}
        {gain ? (
          <View style={[st.badgeNew, { flexDirection: "row", alignItems: "center", gap: 12 }]}>
            <Chef mood="joy" size={64} ground />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ fontSize: 17, fontWeight: "700", color: C.ink }}>내 요리에 저장했어요</Text>
            </View>
          </View>
        ) : null}
        {offerLogin ? (
          <View style={[s.card, { gap: 10 }]}>
            <Text style={{ fontSize: 16, fontWeight: "700", color: C.ink }}>로그인하면 휴대폰을 바꿔도{"\n"}기록이 그대로예요</Text>
            <View style={[s.row, { gap: 8 }]}>
              <Button small title="로그인하기" icon="log-in-outline" onPress={() => router.push({ pathname: "/login", params: { next: `/card?id=${rec.id}`, first: "1" } })} />
              <Button small kind="ghost" title="나중에" onPress={() => setOfferLogin(false)} />
            </View>
          </View>
        ) : null}
        {gain ? (
          <View style={s.card}>
            <Text style={{ fontWeight: "700", color: C.ink }}>{nextGoal(data.records)}</Text>
            <View style={[s.row, { justifyContent: "space-between" }]}>
              {weekDots(data.records).map((d) => (
                <View key={d.day} style={{ alignItems: "center", gap: 4 }}>
                  <View style={[st.wdot, d.on && { backgroundColor: C.brand, borderColor: C.brand }]}>{d.on ? <Icon name="checkmark" size={16} color="#fff" /> : null}</View>
                  <Text style={[s.small, d.today && { color: C.brand, fontWeight: "700" }]}>{d.today ? "오늘" : d.day}</Text>
                </View>
              ))}
            </View>
            <Text style={[s.small, { color: C.brandInk }]} onPress={() => router.push("/ranking")}>{cardRankLine(place)}</Text>
            <Button small kind="ghost" title="홈으로" icon="home-outline" onPress={() => backToTab(router, "/")} style={{ alignSelf: "flex-start" }} />
          </View>
        ) : null}
        <View style={[s.card, { padding: 0, overflow: "hidden" }]}>
          <CoverBlock uri={coverThumb(rec)} canChange={!rec.sample} onChange={() => setPickCover(true)} />
          <View style={{ padding: 16, gap: 10 }}>
            {/* S15P31E109-434 (진미리): the name can change after saving, e.g. "오늘의 요리" -> "김치볶음밥", so search finds it */}
            <View style={[s.row, { gap: 4 }]}>
              <Text style={[s.title, { flexShrink: 1 }]}>{rec.dish}</Text>
              {saved && !saved.sample ? (
                <Pressable onPress={() => setRenaming(true)} accessibilityRole="button" accessibilityLabel="요리 이름 바꾸기" hitSlop={8} style={({ pressed }) => [st.rename, pressed && s.pressed]}>
                  <Icon name="create-outline" size={20} color={C.ink2} />
                </Pressable>
              ) : null}
            </View>
            <Text style={s.small}>{dayLabel(rec.date)} · {rec.steps.length}단계 · {mmss(rec.duration)}</Text>
            {/* S15P31E109-891: a record made with 따라 찍기 says which card it followed (on this phone only) */}
            {followLine(rec) ? <Text style={st.followed}>{followLine(rec)}</Text> : null}
            {(stepsOpen ? rec.steps : rec.steps.slice(0, STEPS_SHOWN)).map((x, i) => (
              <View key={i} style={s.row}>
                <View style={st.num}><Text style={{ color: "#fff", fontWeight: "700", fontSize: 12 }}>{i + 1}</Text></View>
                <Text style={{ flex: 1, fontSize: 15, color: C.ink }}>{x.label}</Text>
                <Text style={s.small}>{mmss(x.start)}</Text>
              </View>
            ))}
            {rec.steps.length > STEPS_SHOWN ? (
              <Pressable onPress={() => setStepsOpen(!stepsOpen)} accessibilityRole="button" accessibilityState={{ expanded: stepsOpen }} hitSlop={6}
                style={({ pressed }) => [st.more, pressed && s.pressed]}>
                <Text style={st.moreText}>{stepsOpen ? "접기" : `단계 ${rec.steps.length}개 모두 보기`}</Text>
                <Icon name={stepsOpen ? "chevron-up" : "chevron-down"} size={16} color={C.ink2} />
              </Pressable>
            ) : null}
          </View>
        </View>

        {/* a sample is never saved, so its recipe form and the training/mark switches would only be typed into and lost:
            the sample goes straight from the recipe to "내 요리 찍기" (-466) */}
        {rec.sample ? null : <>
        {/* 0.4.17: 더 채우기 · 모두 선택 — 레시피 정보는 질문 카드(lib/recipeqs.ts, Info 형식 그대로), 공개 설정은 한 줄 요약(바꾸기를 누르면 펼쳐짐) */}
        <View style={{ marginTop: 12 }}>
          <Section title="더 채우기 · 모두 선택">
            <RecipeQuestions info={info} onChange={setInfo} dish={rec.dish} labels={rec.steps.map((x) => x.label)} />
            <SettingRow label="공개 설정" hint={`${mark ? "쿠킹테이블 표시" : "쿠킹테이블 표시 안 함"}${saved ? " · 둘러보기 보이기 설정" : ""}`}
              right={<Pressable onPress={() => setPrivacyOpen(!privacyOpen)} hitSlop={8} accessibilityRole="button" accessibilityState={{ expanded: privacyOpen }} accessibilityLabel="공개 설정 바꾸기"
                style={({ pressed }) => [st.pick, pressed && s.pressed]}>
                <Text style={st.pickText}>{privacyOpen ? "접기" : "바꾸기"}</Text><Icon name={privacyOpen ? "chevron-up" : "chevron-down"} size={18} color={C.ink3} />
              </Pressable>} />
            {privacyOpen ? (
              <View style={[s.card, { gap: 12 }]}>
                <View style={s.row}><View style={{ flex: 1 }}><Text style={st.optTitle}>공유할 때 쿠킹테이블 표시</Text></View><Toggle value={mark} onValueChange={setMark} /></View>
                {/* S15P31E109-912: the owner hides this record from 둘러보기 (shown by default once the AI has split it on the server) */}
                {saved ? <FeedSwitch clientId={rec.id} /> : null}
              </View>
            ) : null}
          </Section>
        </View>
        </>}

        {/* -510: 리워드 신청 for this record, right where its 학습 동의 switch is; only while the server's rewards are on */}
        {saved && !rec.sample && cash ? (
          <View style={[s.card, { gap: 10 }]}>
            <View style={[s.row, { justifyContent: "space-between" }]}>
              <Text style={s.h2}>리워드</Text>
              <Text style={[s.small, { color: C.brandInk, fontWeight: "700" }]} onPress={() => router.push("/points")} accessibilityRole="link">내 포인트 ›</Text>
            </View>
            {mine ? (
              <Text style={s.body}>
                {STATE_LABEL[mine.state] ?? mine.state}{mine.points ? ` · ${won(mine.points)}` : ""}
                {mine.state === "screened_out" && failedGates(mine, cash.campaign?.min_duration_s).length ? `\n${failedGates(mine, cash.campaign?.min_duration_s).join("\n")}` : ""}
              </Text>
            ) : null}
            {(!mine || mine.state === "screened_out") ? <RewardApply records={[rec]} campaign={cash.campaign} submitted={new Set()} screenedOut={new Set(cash.submissions.filter(x=>x.state==="screened_out").map(x=>x.client_id))} onDone={() => fetchCashPoints().then((v) => v && setCash(v))} /> : null}
          </View>
        ) : null}
        {rec.sample ? (
          <View style={[s.card, { gap: 10, backgroundColor: C.brandSoft, borderColor: C.brandSoft }]}>
            <View style={s.row}><Chef mood="joy" size={56} ground /><Text style={{ flex: 1, fontWeight: "700", color: C.ink }}>내 요리를 찍으면 이런 레시피 카드가 만들어지고 '내 요리' 탭에 모여요.</Text></View>
            {/* -378 (proposal A): the reward is the line above, the button says what happens */}
            <Button title="내 요리 찍기" icon="videocam-outline" onPress={() => { setDraft(null, null); router.replace("/capture"); }} />
            <Button kind="ghost" title="홈으로" onPress={() => { setDraft(null, null); backToTab(router, "/"); }} />
          </View>
        ) : !done ? (
          <View style={{ gap: 8 }}>
            <Button title={saving ? "저장하는 중…" : "내 요리에 저장하기"} icon="bookmark-outline" onPress={saveAndOffer} disabled={saving} />
          </View>
        ) : null}
        {/* 0.4.17: the one filled button, at the very bottom (장효준 11-22: 시안대로 맨 아래) */}
        {!rec.sample ? <View style={{ marginTop: 8 }}>{shareBlock}</View> : null}
        {removing ? <Text style={[s.small, { textAlign: "center" }]}>지우는 중…</Text> : null}
      </ScrollView></KeyboardSafe>
      {/* ⋯ 메뉴: 이름 바꾸기 · (사진이 없는 단계가 있을 때) 영상에서 사진 다시 만들기 · 이 기록 지우기 */}
      {menu ? (
        <Pressable style={StyleSheet.absoluteFill} onPress={() => setMenu(false)} accessibilityLabel="메뉴 닫기">
          <View style={st.menu} accessibilityRole="menu">
            <Pressable onPress={menuDo(() => setRenaming(true))} accessibilityRole="menuitem" style={({ pressed }) => [st.menuItem, pressed && { backgroundColor: C.sunk }]}>
              <Icon name="create-outline" size={18} color={C.ink} /><Text style={st.menuText}>이름 바꾸기</Text>
            </Pressable>
            {lacksPhotos ? (
              <Pressable onPress={menuDo(() => void remake())} disabled={!!work} accessibilityRole="menuitem" style={({ pressed }) => [st.menuItem, pressed && { backgroundColor: C.sunk }]}>
                <Icon name="images-outline" size={18} color={C.ink} /><Text style={st.menuText}>영상에서 사진 다시 만들기</Text>
              </Pressable>
            ) : null}
            <Pressable onPress={menuDo(() => void remove())} disabled={removing} accessibilityRole="menuitem" accessibilityLabel="이 기록 지우기" style={({ pressed }) => [st.menuItem, pressed && { backgroundColor: C.sunk }]}>
              <Icon name="trash-outline" size={18} color="#c8443a" /><Text style={[st.menuText, { color: "#c8443a" }]}>이 기록 지우기</Text>
            </Pressable>
          </View>
        </Pressable>
      ) : null}
      {sheet}
      <RenameSheet rec={saved} open={renaming} onClose={() => setRenaming(false)} />
      <CoverSheet open={pickCover} steps={rec.steps} cover={cover} photo={coverPhoto} onPick={chooseCover} onClose={() => setPickCover(false)} />
    </SafeAreaView>
  );
}

// the record's cover on the card. -692: a photo whose file is gone is left out like a record that has none (not an empty box over the title)
function CoverBlock({ uri, canChange, onChange }: { uri: string | undefined; canChange: boolean; onChange: () => void }) {
  const p = usePhoto(uri);
  if (!p.uri) return null;
  return (
    <View>
      {/* S15P31E109-888: cover, written out: a photo of another shape fills the 16:10 band cut at its middle, never stretched to it */}
      <Image source={{ uri: p.uri }} style={{ width: "100%", aspectRatio: 16 / 10 }} contentFit="cover" cachePolicy={keepIn(p.uri)} onError={p.onError} />
      {/* 사진 바꾸기 (wireframe v2 11쪽): -389 opens a sheet to choose a step photo or one from the album */}
      {canChange ? (
        <Pressable onPress={onChange} style={({ pressed }) => [st.coverBtn, pressed && s.pressedCard]} accessibilityRole="button" accessibilityLabel="사진 바꾸기">
          <Icon name="images-outline" size={15} color="#fff" />
          <Text style={{ color: "#fff", fontWeight: "700", fontSize: 13 }}>사진 바꾸기</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

const st = StyleSheet.create({
  restored: { backgroundColor: C.brandSoft, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10 },
  coverBtn: { position: "absolute", right: 10, bottom: 10, flexDirection: "row", alignItems: "center", gap: 5, backgroundColor: "rgba(0,0,0,0.55)", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 9 },
  wdot: { width: 30, height: 30, borderRadius: 15, borderWidth: 1.5, borderColor: C.line, alignItems: "center", justifyContent: "center" },
  badgeNew: { backgroundColor: C.brandSoft, borderRadius: 12, padding: 14 },
  num: { width: 24, height: 24, borderRadius: 12, backgroundColor: C.brand, alignItems: "center", justifyContent: "center" },
  optTitle: { fontSize: 15, fontWeight: "700", color: C.ink },
  rename: { width: 40, height: 40, alignItems: "center", justifyContent: "center" },
  followed: { fontFamily: FONT.bold, fontSize: 14, lineHeight: 20, color: C.brandInk },
  more: { flexDirection: "row", alignItems: "center", gap: 4, alignSelf: "flex-start", minHeight: 40 },
  moreText: { fontSize: 14, fontFamily: FONT.bold, color: C.ink2 },
  pick: { flexDirection: "row", alignItems: "center", gap: 2, minHeight: 44, paddingLeft: 12 },
  pickText: { fontSize: 15, lineHeight: 20, fontFamily: FONT.bold, color: C.ink2 },
  menu: { position: "absolute", top: 96, right: 16, minWidth: 230, backgroundColor: C.card, borderRadius: 16, paddingVertical: 6, borderWidth: 1, borderColor: C.line,
    shadowColor: "#2b1d14", shadowOpacity: 0.18, shadowRadius: 16, shadowOffset: { width: 0, height: 8 }, elevation: 8 },
  menuItem: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 48, paddingHorizontal: 16 },
  menuText: { fontSize: 15, fontFamily: FONT.bold, color: C.ink },
});
