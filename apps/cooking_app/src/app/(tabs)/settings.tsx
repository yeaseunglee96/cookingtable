import { Sheet } from "../../components/Sheet";
import { SHOW_OPTIONAL_CONSENT_SETTINGS } from "../../lib/consentVisibility";
import { PAPER_TEST_MODE } from "../../lib/paperTestPolicy";
import { RECRUITMENT_EVALUATION_MODE } from "../../lib/recruitmentMode";
import { SHOW_NAVER_CAFE_LINK } from "../../lib/channels";
// 설정: device data summary, per-record consent (withdraw any time) and delete,
// sending of consented videos to 로보터블 through the team server (a button and a sheet each time, S15P31E109-562),
// the developer-only sending to the test request-service, share mark default.
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { useFocusEffect, useRouter } from "expo-router";
import { memo, useCallback, useEffect, useRef, useState } from "react";
import { Linking, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../../components/ConfirmSheet";
import { Photo } from "../../components/Photo";
import { UsageConsent } from "../../components/UsageConsent";
import { BackBar, Button, Chef, Icon, toast, Toggle } from "../../components/ui";
import { freeSpace } from "../../lib/devicespace";
import { coverThumb, dayLabel } from "../../lib/domain";
import { level } from "../../lib/rewards";
import { useApp } from "../../lib/state";
import * as Store from "../../lib/store";
import { C, s } from "../../lib/theme";
import { useTabSpace } from "../../lib/tabspace";
import { setTrainDefault, trainDefault } from "../../lib/trainpref";
import type { Rec } from "../../lib/types";
import { storageRows } from "../../lib/storageinfo";
import { beforeDelete, CANCELLED_NOTE, canChangeTrainingConsent, deliverBlock, isEvaluationRecord, deliveryNote, deliverySummary, isCancelled, isSending, MASTER_NOTE, SEND_BODY, SEND_CONFIRM, SEND_TITLE, sendAllTitle, startSending, stopSending, withdraw } from "../../lib/delivery";
import * as Up from "../../lib/upload";
import * as Svc from "../../lib/appsvc";
import * as Auth from "../../lib/auth";
import { LATER_NOTE, logoutLine } from "../../lib/logoutcore";
import { DELETE_ACCOUNT_NOTE, deleteAccountBody, hasPaidRewards, logoutBody } from "../../lib/logoutwipe";
import { unsentCount } from "../../lib/infosync";   // S15P31E109-972
import * as Pub from "../../lib/publish";
import { INSTA_AGAIN, instaNotice, instaRowLine } from "../../lib/publishnotice";

// pages kept by the team server (진미리, 2026-10-29); the phone app opens them in the browser
const LEGAL = "https://k15e109.p.ssafy.io/legal";

// S15P31E109-922: the 알림 rows (매일 요리 기록 알림, -909's time picker) are gone from 설정; the picker and its rules stay in
// components/RemindTime.tsx and lib/remindcore.ts, and an old schedule is cancelled at start (lib/remind.ts stopDailyReminder).

// 이 휴대폰에 저장된 데이터 (S15P31E109-909, 팀원 QA 11/17): lib/storageinfo.ts names every line. The videos are measured here, in this component's own
// state: the answer arrives a moment after the screen opens, and it used to redraw the whole screen when it did.
const StoredData = memo(function StoredData({ recs }: { recs: Rec[] }) {
  const [space, setSpace] = useState<{ count: number; bytes: number } | null>(null);
  const [free, setFree] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    Store.usage(recs.map((r) => r.id)).then((v) => v, () => ({ count: 0, bytes: 0 })).then((v) => { if (live) { setSpace(v); setFree(freeSpace()); } });
    return () => { live = false; };
  }, [recs.length]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View style={st.list}>
      {storageRows({ space, free, records: recs.length }).map((row) => (
        <View key={row.key} style={[s.row, st.item, { justifyContent: "space-between" }]}>
          <View style={{ flex: 1 }}><Text style={st.opt}>{row.label}</Text>{row.hint ? <Text style={s.small}>{row.hint}</Text> : null}</View>
          <Text style={st.value}>{row.value}</Text>
        </View>
      ))}
    </View>
  );
});

const STATES: Record<string, string> = { queued: "서버 대기", running: "서버 처리 중", publishing: "서버 처리 중", succeeded: "서버 전송 완료", failed: "서버 처리 실패", cancelled: "취소됨" };

export default function Settings() {
  const tabSpace = useTabSpace();   // -510: clear the floating tab bar on phones with a navigation bar
  const { data, updateRecord, setMarkDefault, resetAll, retryPending, restoreFromService, syncToService, wipeForLogout, settleForLogout } = useApp();
  const [showConsent, setShowConsent] = useState(false);
  // -510: one answer for all my videos (and the new ones); the per-video switches stay, folded under it
  const [trainAll, setTrainAll] = useState<boolean | null>(null);
  useFocusEffect(useCallback(() => { trainDefault().then(setTrainAll); }, []));   // the card may have asked meanwhile
  const [showLab, setShowLab] = useState(false);
  // -390 (진미리: "서버로 보내기" means nothing to a user): the team's test tools are hidden; tapping the version line five
  // times shows or hides them again on this device, like a phone's developer options
  const [lab, setLab] = useState(false);
  const [taps, setTaps] = useState(0);
  useEffect(() => { AsyncStorage.getItem(LAB_KEY).then((v) => setLab(v === "1"), () => {}); }, []);
  function tapVersion() {
    const n = taps + 1;
    if (n < 5) return setTaps(n);
    setTaps(0);
    const on = !lab;
    setLab(on);
    AsyncStorage.setItem(LAB_KEY, on ? "1" : "0").catch(() => {});
    toast(on ? "시험 기능을 열었어요" : "시험 기능을 숨겼어요");
  }
  // questions before deleting or logging out rise as a sheet instead of a browser/system dialog (S15P31E109-348)
  const [sheet, ask] = useConfirmSheet();
  const [up, setUp] = useState<Up.UploadConfig>({ enabled: false, base: "", user: "", pass: "" });
  const [status, setStatus] = useState("");
  useEffect(() => { Up.config().then(setUp); }, []);
  const [svc, setSvc] = useState<Svc.SvcConfig>({ enabled: false, base: "", ownerId: "", nickname: "", registered: false });
  const [svcMsg, setSvcMsg] = useState("");
  const svcFocus = useRef(0);
  // test-server fields (server address, test account, test owner id) stay hidden for everyday users
  const [adv, setAdv] = useState(false);
  // login has its own screen (S15P31E109-334); re-read the state whenever this tab comes back into view. null = still checking
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null);
  // 자동 게시 (S15P31E109-391): Naver cafe link state; the web comes back here with ?naver=ok|denied|expired|failed
  const [naver, setNaver] = useState<Pub.PublishStatus["naver"] | null>(null);
  const [naverMsg, setNaverMsg] = useState(() => {
    const r = Platform.OS === "web" ? new URLSearchParams(location.search).get("naver") : null;
    return r === "ok" ? "네이버를 연결했어요" : r === "denied" ? "네이버 연결을 취소했어요" : r ? "네이버를 연결하지 못했어요. 다시 해 주세요" : "";
  });
  // S15P31E109-889: the 네이버 카페 line is hidden (lib/channels.ts), so its status is not asked for either
  useEffect(() => { if (SHOW_NAVER_CAFE_LINK && loggedIn && svc.registered) Pub.publishStatus().then((r) => setNaver(r.naver), () => setNaver(null)); }, [loggedIn, svc.registered]); // eslint-disable-line react-hooks/exhaustive-deps
  const [admin, setAdmin] = useState(false);
  // asked whenever the server is joined (login token, or a test server's owner id); a non-operator just gets 403 once
  useEffect(() => { if (svc.enabled && svc.registered) Svc.isRewardAdmin().then(setAdmin); else setAdmin(false); }, [loggedIn, svc.enabled, svc.registered]);
  async function linkNaver() {
    if (naver?.connected) {
      if (!(await ask({ title: "네이버 연결을 끊을까요?", body: "카페에 바로 올리기를 쓰려면 다시 연결해야 해요.", confirm: "연결 끊기", tone: "brand", icon: "link-outline" }))) return;
      await Pub.disconnectNaver().catch(() => {}); setNaver({ ...naver, connected: false }); setNaverMsg("연결을 끊었어요"); return;
    }
    if (await Pub.connectNaver().catch(() => false)) { setNaver(naver ? { ...naver, connected: true } : naver); setNaverMsg("네이버를 연결했어요"); }
  }
  // 구글 (S15P31E109-394): one link for Blogger posts and YouTube Shorts; the web comes back with ?google=ok|noblog|denied|…
  const [google, setGoogle] = useState<Pub.GoogleStatus["google"] | null>(null);
  const [googleMsg, setGoogleMsg] = useState(() => {
    const r = Platform.OS === "web" ? new URLSearchParams(location.search).get("google") : null;
    return r === "ok" ? "구글을 연결했어요" : r === "noblog" ? "연결했지만 Blogger 블로그가 없어요. blogger.com에서 만든 뒤 다시 연결해 주세요"
      : r === "denied" ? "구글 연결을 취소했어요" : r ? "구글을 연결하지 못했어요. 다시 해 주세요" : "";
  });
  useEffect(() => { if (loggedIn && svc.registered) Pub.googleStatus().then((r) => setGoogle(r.google), () => setGoogle(null)); }, [loggedIn, svc.registered]); // eslint-disable-line react-hooks/exhaustive-deps
  async function linkGoogle() {
    if (google?.connected) {
      if (!(await ask({ title: "구글 연결을 끊을까요?", body: "블로그·YouTube에 바로 올리기를 쓰려면 다시 연결해야 해요.", confirm: "연결 끊기", tone: "brand", icon: "link-outline" }))) return;
      await Pub.disconnectGoogle().catch(() => {}); setGoogle({ ...google, connected: false, blog_url: "" }); setGoogleMsg("연결을 끊었어요"); return;
    }
    if (await Pub.connectGoogle().catch(() => false)) {
      Pub.googleStatus().then((r) => setGoogle(r.google), () => {}); setGoogleMsg("구글을 연결했어요");
    }
  }
  // 인스타그램 (S15P31E109-401): the web comes back with ?instagram=ok|noaccount|denied|…
  const [insta, setInsta] = useState<Pub.InstagramStatus["instagram"] | null>(null);
  const [instaMsg, setInstaMsg] = useState(() => {
    const r = Platform.OS === "web" ? new URLSearchParams(location.search).get("instagram") : null;
    return r === "ok" ? "인스타그램을 연결했어요" : r === "noaccount" ? "연결했지만 인스타그램 프로페셔널 계정을 찾지 못했어요" : r === "denied" ? "인스타그램 연결을 취소했어요" : r ? "인스타그램을 연결하지 못했어요. 다시 해 주세요" : "";
  });
  useEffect(() => { if (loggedIn && svc.registered) Pub.instagramStatus().then((r) => setInsta(r.instagram), () => setInsta(null)); }, [loggedIn, svc.registered]); // eslint-disable-line react-hooks/exhaustive-deps
  // -769: the link lasts about 60 days: the row says so from 7 days before ("N일 뒤 끝나요 · 다시 연결") and once it has ended
  const instaNote = instaNotice(insta);
  async function reconnectInsta() {
    // connect again without disconnecting first: the server keeps the row and moves its end
    if (await Pub.connectInstagram().catch(() => false)) { Pub.instagramStatus().then((r) => setInsta(r.instagram), () => {}); setInstaMsg("인스타그램을 다시 연결했어요"); }
  }
  async function linkInsta() {
    if (insta?.connected) {
      if (!(await ask({ title: "인스타그램 연결을 끊을까요?", body: "인스타그램에 바로 올리기를 쓰려면 다시 연결해야 해요.", confirm: "연결 끊기", tone: "brand", icon: "link-outline" }))) return;
      await Pub.disconnectInstagram().catch(() => {}); setInsta({ ...insta, connected: false, account: "" }); setInstaMsg("연결을 끊었어요"); return;
    }
    if (await Pub.connectInstagram().catch(() => false)) { Pub.instagramStatus().then((r) => setInsta(r.instagram), () => {}); setInstaMsg("인스타그램을 연결했어요"); }
  }
  useFocusEffect(useCallback(() => {
    const focus = ++svcFocus.current;
    setSvcMsg("");
    setSvc((previous) => ({ ...previous, nickname: "", registered: false, accountBinding: undefined }));
    setLoggedIn(null);
    Svc.svcConfig().then((value) => { if (focus === svcFocus.current) setSvc(value); });
    if (!Auth.loginSupported) setLoggedIn(false);
    else Auth.accessToken().then((t) => { if (focus === svcFocus.current) setLoggedIn(!!t); });
    return () => { if (focus === svcFocus.current) svcFocus.current++; };
  }, []));
  const leaving = useRef(false);   // S15P31E109-972: a second tap while the first logout waits for the server
  async function logout() {
    if (leaving.current) return;
    leaving.current = true;
    try {
      // S15P31E109-972 (S22, 0.4.11~0.4.12): what the person fixed (a step name) and wrote (인분·난이도) is on the server only once it was sent. A record saved a moment ago may
      // still be on its way, and logging out empties the phone (the queue too), so it is sent first (at most a few seconds) and the question counts only what could not go.
      // It used to count the queue as it was at the tap, and the phone was emptied right after whatever the answer.
      if (unsentCount(data.records, data.pending) > 0) toast("서버에 올리는 중이에요…");
      const unsent = await settleForLogout();
      // S15P31E109-936 (장효준 결정 11/17): logging out empties this phone (lib/logoutwipe.ts); the question says so, with the records not yet sent
      if (!(await ask({ title: "로그아웃할까요?", body: logoutBody(unsent), confirm: "로그아웃", icon: "log-out-outline", tone: "brand" }))) return;
      // -766 (QA C-14): offline the server's part comes later and the person is told so. The message line (svcMsg) shows only in the
      // folded lab section, so on an emulator in airplane mode nothing on screen said it: a toast does
      const result = await Auth.logout();
      await wipeForLogout();
      forgetAccountLines();
      setLoggedIn(false); setSvcMsg(logoutLine(result));
      if (result === "later") toast("로그아웃했어요", { sub: LATER_NOTE });
    } finally { leaving.current = false; }
  }
  const setSvcCfg = (p: Partial<Svc.SvcConfig>) => { const n = { ...svc, ...p }; setSvc(n); Svc.saveSvcConfig(n); };
  // 계정 (S15P31E109-351): change the nickname others see, or delete everything the team server keeps about me
  const [newName, setNewName] = useState("");
  const [nameOpen, setNameOpen] = useState(false);
  const eraseCount = data.records.length + Object.values(data.others ?? {}).reduce((n, x) => n + x.records.length, 0);
  const [acctMsg, setAcctMsg] = useState("");
  // -389 (진미리): the server refuses a nickname someone else has (unique column, 409); say so plainly next to the field,
  // in red, with the name that was tried — and say why the button is off before it is pressed
  const [nameErr, setNameErr] = useState(false);
  // S15P31E109-938 (QA 0.4.4 이예승): after a change of account 설정 still said "닉네임을 '야호'(으)로 바꿨어요" of the account before. The tab stays
  // mounted, so its lines outlive the login. The lines about the account are cleared at logout, and each time 설정 comes into view (a login, or a
  // change of account, always happens on another screen); the link lines that the web's return address sets (?google=ok …) are cleared only at logout
  function forgetAccountLines(all = true) {
    setAcctMsg(""); setNameErr(false); setNewName(""); setNameOpen(false);
    if (all) { setNaverMsg(""); setGoogleMsg(""); setInstaMsg(""); setTrainMsg(""); }
  }
  useFocusEffect(useCallback(() => { forgetAccountLines(false); }, [])); // eslint-disable-line react-hooks/exhaustive-deps
  async function rename() {
    const name = newName.trim();
    try { setSvc({ ...svc, nickname: await Svc.rename(name) }); setNewName(""); setNameErr(false); setAcctMsg(`닉네임을 '${name}'(으)로 바꿨어요`); toast("닉네임을 바꿨어요"); setNameOpen(false); }
    catch (e) {
      const st = (e as { status?: number }).status;
      setNameErr(true);
      setAcctMsg(st === 409 ? `'${name}'은(는) 이미 다른 사람이 쓰는 닉네임이에요. 다른 이름을 골라 주세요.` : st === 400 ? "닉네임은 2~20자로 적어 주세요." : "닉네임을 바꾸지 못했어요. 잠시 뒤 다시 해 주세요.");
    }
  }
  const nameHint = !newName ? "2~20자. 다른 사람이 쓰는 닉네임은 쓸 수 없어요." : newName.trim().length < 2 ? "2자 이상 적어 주세요." : newName.trim() === svc.nickname ? "지금 쓰는 닉네임이에요." : "";
  async function deleteAccount() {
    // S15P31E109-938 (장효준 11/17): the question says what really happens: the server's records and this phone's records, videos and photos
    // all go, for good. Someone paid a recruitment reward is told that the payment record stays, without the name (the server keeps it as
    // evidence, AppApi.purgeUserRows); the app already asks /participation/me/rewards for the 포인트 screen (15-second memory)
    const paid = hasPaidRewards(await Svc.fetchParticipationRewards());
    if (!(await ask({ title: "계정을 삭제할까요?", body: deleteAccountBody(paid), confirm: "계정 삭제", icon: "warning-outline", tone: "danger" }))) return;
    try {
      await Svc.deleteAccount(); await Auth.deleteLogin();
      // S15P31E109-938: empty this phone the way logging out does (lib/logoutwipe.ts). Before, the records stayed and were taken on by the
      // next login (-757), which contradicted "계정 삭제". No "deleted" marks are written (markDeleted, as 이 기기의 기록 모두 지우기 does):
      // those keep a server copy from coming back, and the server has no records of this account left to come back
      await wipeForLogout();
      forgetAccountLines();
      setLoggedIn(false); setSvc(await Svc.svcConfig()); setAcctMsg("계정을 삭제했어요");
    }
    catch (e) { setAcctMsg((e as Error).message); }
  }
  async function connectSvc(c: Svc.SvcConfig = svc) {
    setSvcMsg("연결 중…");
    const focus = svcFocus.current;
    try {
      const message = await Svc.connect({ ...c, enabled: true });
      if (focus !== svcFocus.current) return;
      setSvcMsg(`연결됐어요 · ${message}`);
      Svc.svcConfig().then((value) => { if (focus === svcFocus.current) setSvc(value); });
      retryPending();
      restoreFromService().then((n) => { if (focus === svcFocus.current && n) setSvcMsg(`다른 휴대폰의 기록 ${n}편을 불러왔어요`); });
    } catch (e) { if (focus === svcFocus.current) setSvcMsg((e as Error).message); }
  }
  const recs = data.records;
  const setCfg = (p: Partial<Up.UploadConfig>) => { const n = { ...up, ...p }; setUp(n); Up.saveConfig(n); };

  async function check() {
    setStatus("연결 확인 중…");
    try { const l = await Up.check(); setStatus(`연결됐어요 · ${l.seconds ? `영상 ${l.seconds}초·` : ""}${Math.round(l.bytes / 1048576)}MB·720p 이하 MP4를 받아요`); }
    catch (e) { setStatus((e as Error).message); }
  }

  async function send(r: Rec) {
    if (RECRUITMENT_EVALUATION_MODE) return;
    const note = (t: string) => updateRecord(r.id, { uploadNote: t });
    try {
      if (r.upload) return updateRecord(r.id, { upload: { ...r.upload, state: await Up.status(r.upload.request_id) }, uploadNote: "" });
      const uri = await Store.videoUri(r.id);
      if (!uri) return note("기기에 영상이 없어요");
      const bad = Up.problems({ mime: r.mime, bytes: r.bytes || 0, duration: r.duration });
      if (bad.length) return note("보낼 수 없음: " + bad.join(", "));
      const res = await Up.send(r, uri, note);
      await updateRecord(r.id, { upload: res, uploadNote: "" });
    } catch (e) { note((e as Error).message); }
  }

  // ---------- 로보터블에 보내기 (S15P31E109-562) ----------
  // For a normal login, no developer switch: only with a login and an account on the record server, and the sheet comes
  // every time. Nothing goes by itself. The video is registered with the record before its first byte is sent (upload.ts),
  // so a withdrawal always finds it; rec.delivery says so (done=false while it is on its way or stopped half way).
  const canSend = loggedIn === true && svc.registered;
  const who = (hasVideo = true) => ({ loggedIn, registered: svc.registered, hasVideo });
  const sum = deliverySummary(recs);
  const todo = canSend ? recs.filter((r) => !r.delivery?.done && !deliverBlock(r, who()) && !isSending(r.id)) : [];
  const [allBusy, setAllBusy] = useState(false);
  const [trainMsg, setTrainMsg] = useState("");
  const [, redraw] = useState(0);   // "on its way" lives outside React (delivery.ts): draw again once a send has stopped

  // "sent" | "skipped" (nothing to do for this record) | "failed" (the record's note says why)
  async function deliverOne(r: Rec): Promise<"sent" | "skipped" | "failed"> {
    if (RECRUITMENT_EVALUATION_MODE) return "skipped";
    const note = (t: string) => updateRecord(r.id, { uploadNote: t });
    const uri = await Store.videoUri(r.id);
    const block = deliverBlock(r, who(!!uri));
    if (block) { await note(block); return "skipped"; }
    if (!startSending(r.id)) return "skipped";   // already on its way: a second tap does nothing
    try {
      // the server must have the record (and the consent) before it takes a video; a record never sent has no step revision
      if (!r.stepRev) { note("서버 확인 중…"); await syncToService(r.id); }
      const got = await Up.deliver(r, uri!, (t) => { note(t); }, {
        onRegistered: async (id) => { if (!(await updateRecord(r.id, { delivery: { upload_id: id, at: new Date().toISOString(), done: false } }))) throw new Error("저장하지 못했어요. 다시 확인해 주세요."); },
        // never give the consent again for a person who took it back while the file was being read
        recover: async (code) => {
          if (isCancelled(r.id)) throw new Error(CANCELLED_NOTE);
          if (code === "record_not_found") await syncToService(r.id); else await Svc.syncConsent(r);
        },
      });
      // the consent was taken back while the last pieces were going up: the server already dropped it, so it is not "sent"
      if (isCancelled(r.id)) { await note(CANCELLED_NOTE); return "failed"; }
      await updateRecord(r.id, { delivery: { ...got, done: true }, uploadNote: "" });
      return "sent";
    } catch (e) { await note(isCancelled(r.id) ? CANCELLED_NOTE : (e as Error).message); return "failed"; }   // after a withdrawal the server answers "not found": say what happened instead
    finally { stopSending(r.id); redraw((n) => n + 1); }
  }
  async function sendOne(r: Rec) {
    if (isSending(r.id)) return;
    if (!(await ask({ title: SEND_TITLE, body: SEND_BODY, confirm: SEND_CONFIRM, icon: "cloud-upload-outline", tone: "brand" }))) return;
    await deliverOne(r);
  }
  // one question for all of them; a failure (offline, server busy) stops the run and the record says why
  async function sendAll() {
    if (RECRUITMENT_EVALUATION_MODE || allBusy || !todo.length) return;
    if (!(await ask({ title: sendAllTitle(todo.length), body: SEND_BODY, confirm: SEND_CONFIRM, icon: "cloud-upload-outline", tone: "brand" }))) return;
    setAllBusy(true);
    try { for (const r of todo) if ((await deliverOne(r)) === "failed") break; }
    finally { setAllBusy(false); }
  }

  // consent switches. A video that is on the team server goes off only after the server accepted the withdrawal (delivery.ts)
  async function changeOne(r: Rec, v: boolean) {
    if (!canChangeTrainingConsent(r, v)) return;
    if (v) { updateRecord(r.id, { train: true }); if (svc.enabled) Svc.syncConsent({ ...r, train: true }).catch(() => {}); return; }
    const w = await withdraw(r, Svc.syncConsent, svc.enabled);
    updateRecord(r.id, w.ok ? w.patch : { uploadNote: w.note });
  }
  async function changeAll(v: boolean) {
    setTrainMsg("");
    let kept = 0;
    // turning it off withdraws every video; turning it on agrees for the ones already here too
    for (const r of recs) {
      if (r.sample || r.train === v || !canChangeTrainingConsent(r, v)) continue;
      if (v) { updateRecord(r.id, { train: true }); if (svc.enabled) Svc.syncConsent({ ...r, train: true }).catch(() => {}); continue; }
      const w = await withdraw(r, Svc.syncConsent, svc.enabled);
      if (w.ok) updateRecord(r.id, w.patch); else kept++;
    }
    if (kept) setTrainMsg(`서버에 보낸 영상 ${kept}편은 서버에 연결하지 못해서 아직 동의를 끌 수 없어요. 연결된 뒤 영상별로 다시 꺼 주세요`);
  }
  // "기록 모두 지우기": videos on the server are taken back first, or the copies would stay with nobody able to reach them
  async function eraseAll() {
    for (const r of recs) {
      const note = await beforeDelete(r, Svc.syncConsent);
      if (note) { toast(note, { tone: "error" }); return; }
    }
    resetAll();
  }

  return (
    <SafeAreaView style={s.screen} edges={["top"]}>
      <ScrollView contentContainerStyle={[s.page, { paddingBottom: tabSpace }, { paddingTop: 8 }]}>
        {/* 5060 D3-B: 설정 opens from the gear on 기록장, so it says the way back */}
        {/* S15P31E109-894 (K스타일 점검): the same "← 화면 이름" bar as 내 포인트·주간 랭킹 instead of "‹ 기록장" over a second title */}
        <BackBar title="설정" onBack={() => (router.canGoBack() ? router.back() : router.replace("/me"))} />
        {/* profile (wireframe 12): who I am on the team server, or why logging in helps */}
        {/* -378 (proposal A): settings are grouped line lists; the profile is a row, not an orange box */}
        <View style={[s.row, { paddingVertical: 8 }]}>
          <Chef size={54} ground />
          <View style={{ flex: 1, gap: 2 }}>
            {loggedIn ? (
              <>
                <Text style={{ fontSize: 17, fontWeight: "700", color: C.ink }}>{svc.registered ? svc.nickname || "요리사" : "로그인했어요"}</Text>
                {/* -380: two short lines instead of one that broke after "기록이" on a 390px phone */}
                <Text style={[s.small, { color: C.brandInk }]}>Lv.{level(data.records).lv} {level(data.records).title}</Text>
                {svc.registered ? <Text style={s.small}>기록이 서버에 안전하게 보관돼요</Text> : null}
              </>
            ) : (
              <>
                <Text style={{ fontSize: 16, fontWeight: "700", color: C.ink }}>로그인하지 않았어요</Text>
              </>
            )}
          </View>
          {loggedIn ? <Button small kind="ghost" title="로그아웃" onPress={logout} />
            : loggedIn === false && Auth.loginSupported ? <Button small title="로그인" onPress={() => router.push("/login?next=/settings")} /> : null}
        </View>
        {/* S15P31E109-929 (장효준 결정 11/17): the "참여와 활용 동의" group is gone from 설정 (its two buttons opened /participation and
            /usage-consent; both screens stay, for the links they open from each other and from older app versions) */}
        {/* S15P31E109-922: the notification group (the daily cooking reminder) is gone; an old schedule is cancelled at start (lib/remind.ts) */}
        <Text style={st.group}>공유와 학습</Text>
        <View style={st.list}>
          <View style={[s.row, st.item]}>
          <View style={{ flex: 1 }}><Text style={st.opt}>공유할 때 쿠킹테이블 표시</Text><Text style={s.small}>새 카드에 기본으로 적용돼요.</Text></View>
          <Toggle value={data.markDefault} onValueChange={setMarkDefault} accessibilityLabel="공유할 때 쿠킹테이블 표시" />
          </View>
          {/* -551: the way to the 내 목소리 screen (-549); the voice is kept on the server, so only once the server is joined */}
          {loggedIn && svc.registered ? (
            <Pressable style={({ pressed }) => [s.row, st.item, { justifyContent: "space-between" }, pressed && s.pressed]} onPress={() => router.push("/myvoice")} accessibilityRole="link">
              <View style={{ flex: 1 }}><Text style={st.opt}>숏폼을 내 목소리로</Text><Text style={s.small}>녹음 파일을 올리면 숏폼 해설을 내 목소리로 읽어요</Text></View>
              <Icon name="chevron-forward" size={18} color={C.ink3} />
            </Pressable>
          ) : null}
          {!RECRUITMENT_EVALUATION_MODE ? <View style={[s.row, st.item]}>
            <View style={{ flex: 1 }}>
              <Text style={st.opt}>내 요리 영상을 단계 나누기 개선에 쓰기</Text>
              <Text style={s.small}>{MASTER_NOTE}</Text>
              {trainMsg ? <Text style={[s.small, { color: "#c8443a", fontWeight: "600" }]} accessibilityRole="alert">{trainMsg}</Text> : null}
            </View>
            <Toggle value={!!trainAll} accessibilityLabel="내 요리 영상을 단계 나누기 개선에 쓰기" onValueChange={(v) => { setTrainAll(v); setTrainDefault(v); changeAll(v); }} />
          </View>
          : null}
          {/* -562: where a video can go. The send button is per video (below) or for all at once; each time a sheet asks first */}
          {canSend && !RECRUITMENT_EVALUATION_MODE ? (
            <View style={[s.row, st.item]}>
              <View style={{ flex: 1 }}>
                <Text style={st.opt}>로보터블에 보내기</Text>
                <Text style={s.small}>{sum.text}</Text>
                <Text style={[s.small, st.link]} accessibilityRole="link" onPress={() => Linking.openURL(`${LEGAL}/privacy`)}>개인정보처리방침 보기</Text>
              </View>
              {todo.length ? <Button small kind="ghost" title="모두 보내기" icon="cloud-upload-outline" onPress={sendAll} disabled={allBusy} /> : null}
            </View>
          ) : null}
          {SHOW_OPTIONAL_CONSENT_SETTINGS && <Pressable style={({ pressed }) => [s.row, st.item, { justifyContent: "space-between" }, st.last, pressed && s.pressed]} onPress={() => setShowConsent(!showConsent)} accessibilityRole="button" accessibilityState={{ expanded: showConsent }} {...(Platform.OS === "web" ? { "aria-expanded": showConsent } : {})}>
            <View style={{ flex: 1 }}><Text style={st.opt}>{RECRUITMENT_EVALUATION_MODE ? "이전 학습 동의 끄기" : "영상별로 고르기"}</Text><Text style={s.small}>빼고 싶은 영상만 끌 수 있어요</Text></View>
            <Text style={{ fontWeight: "700", color: C.brand }}>{recs.filter((r) => r.train).length} / {recs.length}개</Text>
            <Icon name={showConsent ? "chevron-up" : "chevron-down"} size={18} color={C.ink3} />
          </Pressable>}
          {/* -385 (진미리): the list opens right under the row that opened it, inside the same group.
              -389: the "얼굴·목소리 자동 가림 · 준비 중" row is gone — a feature that does not exist yet is not a setting */}
          {SHOW_OPTIONAL_CONSENT_SETTINGS && showConsent ? (
            <View style={st.sub}>
              {recs.some(r => !RECRUITMENT_EVALUATION_MODE || r.train) ? recs.filter(r => !RECRUITMENT_EVALUATION_MODE || r.train).slice().reverse().map((r) => (
                <View key={r.id} style={{ gap: 6 }}>
                  <View style={s.row}>
                    <Photo uri={coverThumb(r)} style={st.thumb} placeholder={<View style={[st.thumb, { backgroundColor: C.card, alignItems: "center", justifyContent: "center" }]}><Icon name="restaurant-outline" size={20} color={C.ink3} /></View>} />
                    <View style={{ flex: 1 }}>
                      <Text style={{ fontWeight: "700", color: C.ink }} numberOfLines={1}>{r.dish}</Text>
                      <Text style={s.small}>{dayLabel(r.date)} · {isEvaluationRecord(r) ? "모집 평가 자료 · 학습 제외" : r.train ? "학습에 써요" : "학습에 안 써요"}{r.upload && !isEvaluationRecord(r) && Up.trainingUploadAllowed(r.upload) ? ` · ${STATES[r.upload.state] || r.upload.state}` : ""}{r.uploadNote ? ` · ${r.uploadNote}` : ""}</Text>
                    </View>
                    <Toggle value={r.train} disabled={!r.train && !canChangeTrainingConsent(r, true)} onValueChange={(v) => changeOne(r, v)} accessibilityLabel={`${r.dish} ${RECRUITMENT_EVALUATION_MODE ? "이전 학습 동의 끄기" : "학습 활용 동의"}`} />
                  </View>
                  {canSend && deliveryNote(r) ? <Text style={[s.small, { color: C.brandInk }]}>{deliveryNote(r)}</Text> : null}
                  {!RECRUITMENT_EVALUATION_MODE && canSend && !r.delivery?.done && !deliverBlock(r, who()) ? <Button small kind="ghost" title="로보터블에 보내기" icon="cloud-upload-outline" onPress={() => sendOne(r)} disabled={isSending(r.id)} style={{ alignSelf: "flex-start" }} /> : null}
                  {!RECRUITMENT_EVALUATION_MODE && up.enabled && r.train && !isEvaluationRecord(r) && Up.trainingUploadAllowed(r.upload) ? <Button small kind="ghost" title={r.upload ? "서버 상태 확인" : "서버로 보내기"} icon="cloud-upload-outline" onPress={() => send(r)} style={{ alignSelf: "flex-start" }} /> : null}
                </View>
              )) : <Text style={s.small}>이전에 켠 학습 동의가 없어요.</Text>}
              <Text style={s.small}>동의를 끈 영상은 학습에 쓰지 않아요. 기록 지우기는 내 요리에서 그 요리를 열어서 할 수 있어요.</Text>
            </View>
          ) : null}
        </View>

        {SHOW_OPTIONAL_CONSENT_SETTINGS && loggedIn && svc.registered ? <View style={s.card}><UsageConsent /></View> : null}

        {/* the "이 기기에만 있어요" row repeated the header in bold; it is now the header's own note (-378) */}
        {/* S15P31E109-909 (팀원 QA 11/17): "내가 고친 단계 N곳" is not here any more. It counted the steps marked 틀렸어요 or edited in the saved records, which
            nobody could tell from its name and which stays 0 for anyone who only confirms the AI's steps; it is no data kept on this phone. The same count
            is still shown where it matters: "고친 N곳 +점" on the step review, and the progress of the 꼼꼼한 검수자 badge. */}
        <Text style={st.group}>이 휴대폰에 저장된 데이터</Text>
        <StoredData recs={recs} />


        {loggedIn && svc.registered && ((SHOW_NAVER_CAFE_LINK && naver?.available) || google?.available || insta?.available) ? (
          <>
            <Text style={st.group}>자동 게시</Text>
            {google?.available ? (
              <View style={[s.card, { gap: 8 }]}>
                <View style={s.row}>
                  <View style={{ flex: 1 }}><Text style={st.opt}>구글 (Blogger · YouTube)</Text><Text style={s.small}>{google.connected ? "연결됨 · 블로그 글과 숏폼을 버튼 한 번에 올려요" : "내 블로그·채널에 바로 올려요"}</Text></View>
                  <Button small kind="ghost" title={google.connected ? "연결 끊기" : "연결"} onPress={linkGoogle} />
                </View>
                {google.blog_url ? <Text style={[s.small, { color: C.brand }]} onPress={() => Linking.openURL(google.blog_url)}>내 블로그 열기 ›</Text> : null}
                {googleMsg ? <Text style={s.small}>{googleMsg}</Text> : null}
              </View>
            ) : null}
            {insta?.available ? (
              <View style={[s.card, { gap: 8 }]}>
                <View style={s.row}>
                  <View style={{ flex: 1 }}><Text style={st.opt}>인스타그램</Text>
                    {/* S15P31E109-959: a link whose account name is empty used to read "연결됨 · "; the line is built from the parts there are (lib/publishnotice.ts) */}
                    <Text style={s.small}>{instaRowLine(insta, instaNote)}</Text>
                    {instaNote.kind !== "none" ? <Text style={[s.small, { color: C.brand, fontWeight: "700" }]} onPress={reconnectInsta} accessibilityRole="button">{instaNote.kind === "soon" ? `${instaNote.text} · ` : ""}{INSTA_AGAIN} ›</Text> : null}
                  </View>
                  <Button small kind="ghost" title={insta.connected ? "연결 끊기" : "연결"} onPress={linkInsta} />
                </View>
                {instaMsg ? <Text style={s.small}>{instaMsg}</Text> : null}
              </View>
            ) : null}
            {SHOW_NAVER_CAFE_LINK && naver?.available ? <View style={[s.card, { gap: 8 }]}>
              <View style={s.row}>
                <View style={{ flex: 1 }}><Text style={st.opt}>네이버 카페</Text><Text style={s.small}>{naver.connected ? "연결됨 · 카페 후기를 버튼 한 번에 올려요" : "카페 후기를 바로 올려요"}</Text></View>
                <Button small kind="ghost" title={naver.connected ? "연결 끊기" : "연결"} onPress={linkNaver} />
              </View>
              {naver.cafe_url ? <Text style={[s.small, { color: C.brand }]} onPress={() => Linking.openURL(naver.cafe_url)}>쿠킹테이블 카페 열기 ›</Text> : null}
              {naverMsg ? <Text style={s.small}>{naverMsg}</Text> : null}
            </View> : null}
          </>
        ) : null}
        {loggedIn && svc.registered ? (
          <>
            <Text style={st.group}>계정</Text>
            <View style={st.list}>
              <Pressable accessibilityRole="button" accessibilityLabel="닉네임 바꾸기" onPress={() => setNameOpen(true)} style={({ pressed }) => [s.row, st.item, pressed && s.pressed]}>
                <Text style={[st.opt, { flex: 1 }]}>닉네임</Text><Text style={st.value}>{svc.nickname || "요리사"}</Text><Icon name="chevron-forward" size={18} color={C.ink3} />
              </Pressable>
            </View>
          </>
        ) : null}
        {/* -510: the reward operator pages, only for the team's operator login (the server answers 403 to anyone else) */}
        {admin ? (
          <Pressable style={({ pressed }) => [s.row, st.item, { justifyContent: "space-between", marginTop: 8 }, pressed && s.pressed]} onPress={() => router.push("/admin")} accessibilityRole="link">
            <View style={{ flex: 1 }}><Text style={st.opt}>리워드 운영</Text><Text style={s.small}>심사 · 받기 승인 · 추가 리워드 · 장부</Text></View>
            <Icon name="chevron-forward" size={18} color={C.ink3} />
          </Pressable>
        ) : null}
        {/* signed in but the record server is not joined yet (the automatic join failed): one plain way to retry,
            outside the hidden test tools */}
        {loggedIn && svc.enabled && !svc.registered ? (
          <View style={[s.card, { gap: 8 }]}>
            <Text style={st.opt}>기록을 서버에 아직 연결하지 못했어요</Text>
            <Text style={s.small}>연결되면 다른 휴대폰에서도 기록을 되살리고 랭킹에 올라가요.</Text>
            <Button small kind="ghost" title="다시 연결하기" icon="refresh" onPress={() => connectSvc({ ...svc, nickname: svc.nickname.length >= 2 ? svc.nickname : `요리사${Math.floor(1000 + Math.random() * 9000)}` })} style={{ alignSelf: "flex-start" }} />
            {svcMsg ? <Text style={s.small}>{svcMsg}</Text> : null}
          </View>
        ) : null}
        {lab ? <>
        <Pressable style={({ pressed }) => [s.row, st.item, { justifyContent: "space-between", marginTop: 8 }, pressed && s.pressed]} onPress={() => setShowLab(!showLab)} accessibilityRole="button" accessibilityState={{ expanded: showLab }} {...(Platform.OS === "web" ? { "aria-expanded": showLab } : {})}>
          <Text style={st.opt}>시험 기능</Text><Text style={s.small}>{showLab ? "접기" : "서버로 보내기 · 팀 앱 서비스 ›"}</Text>
        </Pressable>
        {showLab ? (
        <>
        <Text style={[s.small, st.link, { alignSelf: "flex-end" }]} accessibilityRole="button" onPress={() => setAdv(!adv)}>{adv ? "서버 주소 숨기기" : "서버 주소 직접 넣기"}</Text>
        {!PAPER_TEST_MODE ? <View style={s.card}>
          <View style={[s.row, { justifyContent: "space-between" }]}><Text style={s.h2}>서버로 보내기</Text><Text style={s.small}>시험 기능</Text></View>
          <View style={s.row}>
            <View style={{ flex: 1 }}><Text style={st.opt}>학습 동의한 영상을 팀 서버로 보내기</Text><Text style={s.small}>켜면 영상마다 '서버로 보내기' 버튼이 생겨요. 자동으로 보내지 않아요.</Text></View>
            <Toggle value={up.enabled} onValueChange={(v) => setCfg({ enabled: v })} accessibilityLabel="학습 동의한 영상을 팀 서버로 보내기" />
          </View>
          {up.enabled ? (
            <View style={{ gap: 8 }}>
              {adv ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="서버 주소 (비우면 팀 서버 /api)" value={up.base} onChangeText={(t) => setCfg({ base: t })} autoCapitalize="none" keyboardType="url" /> : null}
              {adv ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="계정" value={up.user} onChangeText={(t) => setCfg({ user: t })} autoCapitalize="none" /> : null}
              {adv ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="비밀번호 (앱을 끄면 지워져요)" value={up.pass} onChangeText={(t) => setCfg({ pass: t })} secureTextEntry /> : null}
              <Button kind="ghost" title="연결 확인" onPress={check} />
              {status ? <Text style={s.small}>{status}</Text> : null}
            </View>
          ) : null}
        </View> : null}

        <View style={s.card}>
          <View style={[s.row, { justifyContent: "space-between" }]}><Text style={s.h2}>팀 앱 서비스</Text><Text style={s.small}>시험 기능</Text></View>
          <View style={s.row}>
            <View style={{ flex: 1 }}><Text style={st.opt}>기록·랭킹을 팀 서버와 함께 쓰기</Text><Text style={s.small}>켜면 저장한 기록과 고친 단계가 팀 서버에도 쌓이고, 랭킹이 실제 참가자 순위가 돼요.</Text></View>
            <Toggle value={svc.enabled} onValueChange={(v) => setSvcCfg({ enabled: v })} accessibilityLabel="기록·랭킹을 팀 서버와 함께 쓰기" />
          </View>
          {svc.enabled ? (
            <View style={{ gap: 8 }}>
              {adv ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="서버 주소 (비우면 팀 서버 /api/app/v1)" value={svc.base} onChangeText={(t) => setSvcCfg({ base: t })} autoCapitalize="none" keyboardType="url" /> : null}
              {!loggedIn && !adv ? <Text style={s.small}>위 프로필의 '로그인'을 누르면 자동으로 연결돼요.</Text> : null}
              {adv ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="닉네임 (2~20자)" value={svc.nickname} onChangeText={(t) => setSvcCfg({ nickname: t })} /> : null}
              {adv && (!loggedIn ? <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="시험용 사용자 ID (로그인 없이 시험 서버에 붙일 때)" value={svc.ownerId} onChangeText={(t) => setSvcCfg({ ownerId: t })} autoCapitalize="none" /> : null)}
              {adv || (loggedIn && !svc.registered) ? <Button kind="ghost" title={svc.registered ? "다시 연결하기" : "연결하기"} onPress={() => connectSvc({ ...svc, nickname: svc.nickname.length >= 2 ? svc.nickname : `요리사${Math.floor(1000 + Math.random() * 9000)}` })} disabled={!loggedIn && !svc.ownerId} /> : null}
              {svcMsg ? <Text style={s.small}>{svcMsg}</Text> : null}
              {data.pending.length ? <Text style={s.small}>다시 보낼 기록 {data.pending.length}편 · 연결되면 자동으로 보내요</Text> : null}
            </View>
          ) : null}
        </View>
        </>
        ) : null}
        </> : null}

        <Text style={st.group}>이 휴대폰의 기록 삭제</Text>
        <View style={{ gap: 10 }}>
          <Text style={s.small}>이 휴대폰에 저장된 모든 계정의 기록과 영상을 삭제해요. 삭제한 데이터는 복구할 수 없어요.</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="이 휴대폰 기록 모두 삭제" disabled={!eraseCount}
            style={({ pressed }) => [s.row, st.deleteButton, !eraseCount && { opacity: 0.5 }, pressed && s.pressed]}
            onPress={async () => { if (await ask({ title: "이 휴대폰의 기록을 모두 삭제할까요?", body: `이 휴대폰에 저장된 모든 계정의 기록 ${eraseCount}개와 영상을 삭제해요.\n삭제한 데이터는 복구할 수 없어요.`, confirm: `기록 ${eraseCount}개 삭제`, cancel: "취소", tone: "danger", icon: "trash-outline" })) { await eraseAll(); } }}>
            <Icon name="trash-outline" size={22} color="#b3261e" /><Text style={st.dangerText}>이 휴대폰 기록 모두 삭제</Text>
          </Pressable>
        </View>
        {loggedIn && svc.registered ? <>
          <Text style={st.group}>계정 삭제</Text>
          <View style={{ gap: 10 }}>
            {/* S15P31E109-970: says what the question and the code do: the server and this phone are both emptied (the old line said the phone's records stay) */}
            <Text style={s.small}>{DELETE_ACCOUNT_NOTE}</Text>
            {/* S15P31E109-909 (코치 의견): a person with a minus (the "remove friend" sign) did not say "your account goes"; the warning triangle does, and stays red */}
            <Pressable onPress={deleteAccount} accessibilityRole="button" style={({ pressed }) => [s.row, st.deleteButton, pressed && s.pressed]}><Icon name="warning-outline" size={22} color="#b3261e" /><Text style={st.dangerText}>계정 삭제</Text></Pressable>
          </View>
        </> : null}

        {!PAPER_TEST_MODE ? <View style={[s.row, { gap: 16 }]}>
          <Text style={[s.small, st.link, s.tap]} accessibilityRole="link" onPress={() => Linking.openURL(`${LEGAL}/privacy`)}>개인정보처리방침</Text>
          <Text style={[s.small, st.link, s.tap]} accessibilityRole="link" onPress={() => Linking.openURL(`${LEGAL}/terms`)}>서비스 약관</Text>
        </View> : null}
        <Text style={[s.small, { textAlign: "center", paddingVertical: 8 }]} onPress={tapVersion} suppressHighlighting>쿠킹테이블 {Constants.expoConfig?.version ?? ""}</Text>
      </ScrollView>
      {sheet}
      <Sheet open={nameOpen} title="닉네임 바꾸기" onClose={() => setNameOpen(false)}>
            <View style={{ gap: 10 }}>
              <View style={s.row}>
                <TextInput style={[s.input, { flex: 1 }, nameErr && { borderColor: "#c8443a" }]} placeholderTextColor={C.hint} placeholder={svc.nickname || "새 닉네임 (2~20자)"} value={newName}
                  onChangeText={(v) => { setNewName(v); setNameErr(false); setAcctMsg(""); }} maxLength={20} accessibilityLabel="새 닉네임" />
                <Button small title="확인" onPress={rename} disabled={newName.trim().length < 2 || newName.trim() === svc.nickname} />
              </View>
              {acctMsg ? (
                <View style={[s.row, { gap: 6, alignItems: "flex-start" }]} accessibilityRole="alert">
                  <Icon name={nameErr ? "alert-circle" : "checkmark-circle"} size={16} color={nameErr ? "#c8443a" : C.green} />
                  <Text style={{ flex: 1, fontSize: 13, lineHeight: 18, fontWeight: "600", color: nameErr ? "#c8443a" : C.green }}>{acctMsg}</Text>
                </View>
              ) : nameHint ? <Text style={s.small}>{nameHint}</Text> : null}
            </View>
      </Sheet>
    </SafeAreaView>
  );
}

const LAB_KEY = "recipick-lab";
const st = StyleSheet.create({
  link: { textDecorationLine: "underline" },
  thumb: { width: 48, height: 48, borderRadius: 10 },
  opt: { fontSize: 15, fontWeight: "700", color: C.ink },
  group: { fontSize: 13, fontWeight: "600", color: C.ink3, marginTop: 8 },
  list: { gap: 0 },
  value: { fontSize: 15, fontWeight: "600", color: C.ink2 },
  deleteButton: { minHeight: 52, paddingHorizontal: 16, paddingVertical: 12, borderRadius: 12, borderWidth: 1, borderColor: "#b3261e", backgroundColor: C.card, justifyContent: "center" },
  item: { minHeight: 56, paddingVertical: 10, borderBottomWidth: 1, borderColor: C.line },
  last: { borderBottomWidth: 0 },
  // opened list under a row: a pale panel tucked into the group, so it reads as that row's contents
  sub: { backgroundColor: C.sunk, borderRadius: 14, padding: 12, gap: 12, marginBottom: 8 },
  danger: { paddingVertical: 10, gap: 2 },
  dangerText: { fontSize: 15, fontWeight: "600", color: "#b3261e" },
});
