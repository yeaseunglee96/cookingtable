import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Linking, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Crypto from "expo-crypto";
import { Button } from "../components/ui";
import { useApp } from "../lib/state";
import * as Store from "../lib/store";
import { accessToken } from "../lib/auth";
import { consentCall } from "../lib/consentHttp";
import { clearEvaluationPending, evaluationOwner, evaluationStatus, sendEvaluation, syncEvaluationSteps, verifyEvaluationPending } from "../lib/upload";
import { evaluationKey, runEvaluation } from "../lib/evaluationGuard";
import { tokenSubject } from "../lib/ratingcore";
import type { Rec } from "../lib/types";
import { consentDestination } from "../lib/participationConsent";
import { pledged, validDocument, type ParticipationDocument, type ParticipationPledge } from "../lib/participationDocument";
import { C, s } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";

type Receipt = { account_id: string | null; profile_pending?: boolean; pledges: ParticipationPledge[]; planned_video_count?: number | null; registration?: { created_at?: string | number } | null; linked_records?: { record_id: string }[]; eligible_records?: { record_id: string; dish: string; recorded_on: string }[] };
type Pending = { client_event_id: string; campaign_id: string; document_version: string; document_sha256: string; checked: boolean[]; name: string; phone: string; email: string; planned_video_count: number };
export default function Participation() {
  const router = useRouter();
  const { next } = useLocalSearchParams<{ next?: string }>();
  const destination = `/usage-consent?next=${encodeURIComponent(consentDestination(next))}`;
  const [document, setDocument] = useState<ParticipationDocument | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [checked, setChecked] = useState<boolean[]>([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [videoCount, setVideoCount] = useState(0);
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [uploadingId, setUploadingId] = useState<string | null>(null);
  const [serverIds, setServerIds] = useState<Record<string, string>>({});
  const account = useRef<string | null>(null);
  const working = useRef(false);
  const mounted = useRef(true);
  const { data, updateRecordIf } = useApp();
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const since = receipt?.registration?.created_at ? new Date(receipt.registration.created_at).getTime() : NaN;
  const localRecords = data.records.filter(record => !record.sample && record.steps.length > 0 && record.made && Number.isFinite(since) && new Date(record.made).getTime() >= since).slice().reverse();

  async function uploadSelected(rec: Rec) {
    if (working.current || !document || !receipt?.account_id || !done) return;
    const linked = (receipt.linked_records ?? []).some(row => row.record_id === serverIds[rec.id]);
    if (!linked && (receipt.linked_records?.length ?? 0) >= (receipt.planned_video_count ?? 0)) {
      setMessage("예약한 영상 편수를 모두 선택했어요."); return;
    }
    working.current = true; setBusy(true); setUploadingId(rec.id); setMessage("");
    let uri: string | null = null;
    try {
      await runEvaluation(evaluationKey(rec.id, ""), 60000, async guard => {
        const check = async () => {
          guard.check();
          const currentToken = await accessToken();
          if (!mounted.current || !account.current || !currentToken || !tokenSubject(account.current) || tokenSubject(currentToken) !== tokenSubject(account.current)) throw new Error("account_changed");
          account.current = currentToken;
          const owner = await evaluationOwner(() => guard.check());
          if (owner !== receipt.account_id) throw new Error("account_changed");
          if (rec.readOwnerSubject && rec.readOwnerSubject !== tokenSubject(currentToken)) throw new Error("account_changed");
          if (rec.upload?.ownerId && rec.upload.ownerId !== owner) throw new Error("account_changed");
          if (!rec.readOwnerSubject && !rec.upload?.ownerId && !serverIds[rec.id]) throw new Error("record_owner_unknown");
          return owner;
        };
        const owner = await check();
        uri = await Store.videoUri(rec.id);
        guard.check();
        if (!uri) throw new Error("local_video_missing");
        // 명시적으로 고른 기록을 먼저 본인 서버 계정에 저장한다. 온라인 영상 업로드는 이 연결이 있어야 시작된다.
        const saved = await consentCall(account.current!, `/records/${encodeURIComponent(rec.id)}`, {
          method: "PUT", body: JSON.stringify({ dish: rec.dish, recorded_on: rec.date, duration_s: Math.max(0.1, rec.duration), share_mark: rec.mark, request_id: rec.upload?.request_id ?? null })
        }) as { record_id?: string };
        guard.check();
        if (!saved.record_id) throw new Error("record_unknown");
        if (mounted.current) setServerIds(values => ({ ...values, [rec.id]: saved.record_id! }));
        await check();
        await consentCall(account.current!, "/participation/me/records", { method: "POST", body: JSON.stringify({ record_id: saved.record_id }) });
        guard.check();
        const campaignId = document.campaign_id;
        let uploaded = rec.upload?.purpose === "evaluation" && rec.upload.campaign_id === campaignId && rec.upload.ownerId === owner && !["failed", "cancelled"].includes(rec.upload.state) ? rec.upload : null;
        if (!uploaded) {
          guard.limit(15 * 60 * 1000);
          uploaded = await sendEvaluation(rec, uri!, campaignId, text => { if (guard.active() && mounted.current) setMessage(text); }, 15 * 60 * 1000, () => !guard.active() || !mounted.current);
          guard.check();
          const raw = await verifyEvaluationPending(rec.id, campaignId, () => guard.check());
          const pendingUpload = raw ? JSON.parse(raw) as { phase?: string; requestId?: string; ownerId?: string } : null;
          if (!pendingUpload || pendingUpload.phase !== "requested" || pendingUpload.requestId !== uploaded.request_id || pendingUpload.ownerId !== owner) throw new Error("upload_unknown");
        } else {
          guard.limit(120000);
          const state = await evaluationStatus(uploaded.request_id, owner, () => guard.check());
          uploaded = { ...uploaded, state };
          if (["failed", "cancelled"].includes(state)) {
            await updateRecordIf(rec.id, current => current.upload?.request_id === uploaded!.request_id, { upload: uploaded });
            throw new Error("processing_failed");
          }
        }
        await check();
        guard.limit(120000);
        const stepRev = await syncEvaluationSteps({ ...rec, upload: uploaded }, campaignId, () => guard.check());
        guard.check();
        const persisted = await updateRecordIf(rec.id,
          current => (!current.upload || current.upload.request_id === rec.upload?.request_id || current.upload.request_id === uploaded!.request_id) && current.stepRev === rec.stepRev && JSON.stringify(current.steps) === JSON.stringify(rec.steps),
          { upload: uploaded, evaluationCampaignId: campaignId, stepRev });
        guard.check();
        if (!persisted) throw new Error("local_save_unknown");
        const strict = await Store.loadStrict();
        guard.check();
        if (!strict.records.some(row => row.id === rec.id && row.upload?.request_id === uploaded!.request_id && row.stepRev === stepRev)) throw new Error("local_save_unknown");
        await clearEvaluationPending(rec.id, campaignId, () => !guard.active());
        await check();
        const latest: Receipt = await consentCall(account.current!, "/participation/me");
        if (latest.account_id !== owner || !latest.linked_records?.some(row => row.record_id === saved.record_id)) throw new Error("receipt_unknown");
        if (mounted.current) { setReceipt(latest); setMessage(uploaded.state === "succeeded" ? "선택한 영상의 처리가 끝났고 신청 기록에 연결됐어요." : "선택한 영상이 서버에 올라갔어요. 처리 상태는 나중에 다시 확인해 주세요."); }
      });
    } catch (error) {
      if (!mounted.current) return;
      if ((error as Error).message === "account_changed") { setDocument(null); setReceipt(null); setMessage("계정이 바뀌었어요. 신청한 계정으로 다시 로그인해 주세요."); }
      else if ((error as Error).message === "local_video_missing") setMessage("이 기기에 원본 영상이 없어요. 영상을 보관한 기기에서 다시 선택해 주세요.");
      else if ((error as Error).message === "record_owner_unknown") setMessage("이 요리 기록을 신청 계정에 연결한 이력을 확인할 수 없어요. 원래 계정에서 기록을 서버에 저장한 뒤 다시 불러와 주세요.");
      else if ((error as Error).message === "processing_failed") setMessage("영상 처리가 끝나지 않았어요. 같은 영상을 다시 눌러 새 전송을 시작해 주세요.");
      else setMessage("영상 전송 또는 저장 결과를 확인하지 못했어요. 같은 영상을 다시 눌러 이전 전송 상태부터 확인해 주세요.");
    } finally {
      const temporaryUri = uri as string | null;
      if (temporaryUri?.startsWith("blob:") && typeof URL !== "undefined") URL.revokeObjectURL(temporaryUri);
      working.current = false; if (mounted.current) { setBusy(false); setUploadingId(null); }
    }
  }
  async function refreshServerIds(token: string) {
    const rows = await consentCall(token, "/records") as { records?: { client_id: string; record_id: string }[] };
    setServerIds(Object.fromEntries((rows.records ?? []).filter(row => row.client_id && row.record_id).map(row => [row.client_id, row.record_id])));
  }
  async function load() {
    if (working.current) return;
    working.current = true; setBusy(true); setMessage("");
    try {
      const token = await accessToken();
      if (!token) throw new Error("login");
      const d: ParticipationDocument = await consentCall(token, "/participation/document");
      let me: Receipt;
      try { me = await consentCall(token, "/participation/me"); }
      catch (error) {
        if ((error as { status?: number }).status !== 401) throw error;
        me = { account_id: null, profile_pending: true, pledges: [], planned_video_count: null };
      }
      if (!validDocument(d) || !Array.isArray(me.pledges) || token !== await accessToken()) throw new Error("policy");
      account.current = token; setDocument(d); setReceipt(me); setChecked(d.items.map(() => false)); setPending(null);
      if (me.account_id) await refreshServerIds(token).catch(() => setServerIds({})); else setServerIds({});
    } catch { setDocument(null); setReceipt(null); setMessage("참여 안내를 확인하지 못했어요. 로그인·인터넷 연결을 확인하고 다시 불러와 주세요. 동의한 것으로 기록하지 않아요."); }
    finally { working.current = false; setBusy(false); }
  }
  useEffect(() => { void load(); }, []);
  async function save() {
    if (working.current || !document || !receipt) return;
    if (!pending && (!checked.every(Boolean) || !name.trim() || !validPhone(phone) || !validEmail(email) || videoCount < 1 || videoCount > Math.min(3, document.remaining_count))) return;
    const event = pending ?? { client_event_id: Crypto.randomUUID(), campaign_id: document.campaign_id, document_version: document.version, document_sha256: document.sha256, checked, name: name.trim(), phone: phone.trim(), email: email.trim(), planned_video_count: videoCount };
    working.current = true; setBusy(true); setMessage("");
    try {
      if (!account.current || account.current !== await accessToken()) throw new Error("account");
      await consentCall(account.current, "/participation/me", { method: "POST", body: JSON.stringify(event) });
      const me: Receipt = await consentCall(account.current, "/participation/me");
      if (account.current !== await accessToken() || (receipt.account_id && me.account_id !== receipt.account_id) || !me.account_id || !pledged(document, me.pledges) || me.planned_video_count !== event.planned_video_count) throw new Error("receipt");
      setReceipt(me); setPending(null); setMessage("참여 동의를 서버에서 다시 확인했어요.");
    } catch (error) {
      if ((error as { status?: number }).status === 409) { setDocument(null); setPending(null); setMessage("안내가 바뀌었거나 남은 신청 편수가 부족해요. 현재 상태를 다시 불러와 주세요."); }
      else if ((error as { status?: number }).status === 400) { setPending(null); setMessage("입력한 이름·전화번호·이메일을 확인하고 다시 신청해 주세요."); }
      else if ((error as { status?: number }).status === 410) { setPending(null); setDocument(null); setMessage("모집 기간이 끝났어요. 현재 안내를 다시 불러와 주세요."); }
      else if (account.current !== await accessToken()) { setDocument(null); setPending(null); setMessage("계정이 바뀌었어요. 원래 계정으로 다시 확인해 주세요."); }
      else { setPending(event); setMessage("서버에 저장됐는지 확인하지 못했어요. 같은 선택으로 다시 확인할 수 있어요."); }
    } finally { working.current = false; setBusy(false); }
  }
  const done = !!document && !!receipt && pledged(document, receipt.pledges) && Number.isInteger(receipt.planned_video_count) && (receipt.planned_video_count ?? 0) >= 1;
  return <SafeAreaView style={s.screen}><KeyboardSafe><ScrollView contentContainerStyle={{ padding: 24, gap: 20, maxWidth: 520, width: "100%", alignSelf: "center" }}>
    <Text style={s.title}>모집 참여 안내와 동의</Text>
    <Text style={s.body}>현재 온라인 동의와 이름·연락처, 앞으로 제출할 영상 편수 1~3편을 한 번에 신청해요. 종이 동의서는 받지 않아요.</Text>
    <Button kind="ghost" title="개인정보처리방침 보기" onPress={() => { void Linking.openURL("https://k15e109.p.ssafy.io/legal/privacy"); }} />
    <Button kind="ghost" title="서비스 이용약관 보기" onPress={() => { void Linking.openURL("https://k15e109.p.ssafy.io/legal/terms"); }} />
    {document ? <><Text style={s.h2}>남은 신청 영상 {document.remaining_count}편 / 전체 {document.capacity}편</Text><Text style={s.small}>참여 안내 버전 {document.version}</Text>{document.items.map((text, index) => <Pressable key={index} accessibilityRole="checkbox" aria-checked={done || checked[index]} accessibilityLabel={`참여 안내 ${index + 1} 확인`} accessibilityState={{ checked: done || checked[index], disabled: busy || done || !!pending }} disabled={busy || done || !!pending} onPress={() => setChecked(values => values.map((x, i) => i === index ? !x : x))} style={{ minHeight: 56, paddingVertical: 12, flexDirection: "row", gap: 12 }}><Text style={s.body}>{done || checked[index] ? "☑" : "☐"}</Text><Text style={[s.body, { flex: 1 }]}>{text}</Text></Pressable>)}</> : null}
    {document && !done && !document.closed && !pending ? <View style={{ gap: 12 }}><Text style={s.h2}>신청자 정보</Text><Text style={s.body}>정확한 연락처를 적어 주세요. 잘못 입력해 리워드를 받지 못한 경우 팀은 책임지지 않습니다. 이름은 공개 프로필에 표시되지 않아요.</Text><TextInput style={s.input} accessibilityLabel="이름" placeholder="이름" value={name} onChangeText={setName} autoComplete="name" /><TextInput style={s.input} accessibilityLabel="전화번호" placeholder="전화번호" value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" /><TextInput style={s.input} accessibilityLabel="이메일" placeholder="이메일" value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoComplete="email" /><Text style={s.h2}>앞으로 제출할 영상 편수</Text><View style={{ flexDirection: "row", gap: 8 }}>{[1, 2, 3].filter(n => n <= document.remaining_count).map(n => <Pressable key={n} accessibilityRole="radio" accessibilityState={{ checked: videoCount === n }} onPress={() => setVideoCount(n)} style={{ flex: 1, minHeight: 48, alignItems: "center", justifyContent: "center", borderWidth: 1, borderRadius: 10, borderColor: videoCount === n ? C.brandInk : C.line, backgroundColor: videoCount === n ? C.brandSoft : C.card }}><Text style={s.body}>{n}편 · {n}만 원</Text></Pressable>)}</View></View> : null}
    {document?.closed && !done ? <Text style={s.body}>신청 가능한 영상 편수가 모두 예약되어 모집이 마감됐어요.</Text> : null}
    {done ? <><Text style={s.body}>영상 {receipt?.planned_video_count}편 신청이 서버에 저장돼 있어요. 구간·라벨 별점과 수정 이력은 앱에서 기록돼요.</Text><Text style={s.h2}>제출할 영상 직접 선택</Text><Text style={s.body}>이 기기에 저장된 요리 기록에서 제출할 영상을 직접 골라 주세요. 선택한 영상은 서버에 올린 뒤 신청에 연결됩니다. {receipt?.linked_records?.length ?? 0}/{receipt?.planned_video_count}편 선택했어요.</Text>{localRecords.length ? localRecords.map(record => {
      const linked = (receipt?.linked_records ?? []).some(row => row.record_id === serverIds[record.id]);
      const uploaded = record.upload?.purpose === "evaluation" && record.upload.campaign_id === document?.campaign_id;
      const full = !linked && (receipt?.linked_records?.length ?? 0) >= (receipt?.planned_video_count ?? 0);
      return <View key={record.id} style={{ gap: 6 }}><Text style={s.body}>{record.dish} · {record.date} · {Math.round(record.duration / 60)}분</Text><Button kind="ghost" title={uploadingId === record.id ? "영상 전송 중…" : uploaded && linked ? "전송 상태 다시 확인" : linked ? "선택한 영상 올리기" : "이 영상 선택하고 올리기"} disabled={busy || full} onPress={() => { void uploadSelected(record); }} /></View>;
    }) : <Text style={s.body}>저장된 요리 영상이 없어요. 앱에서 직접 촬영하고 AI가 나눈 단계를 확인·저장한 뒤 다시 오세요.</Text>}<Button kind="ghost" title="신청과 영상 상태 다시 불러오기" disabled={busy} onPress={load} /></> : null}
    {message ? <Text accessibilityRole="alert" style={s.body}>{message}</Text> : null}
    {busy ? <ActivityIndicator color={C.brand} /> : done ? <Button title="후기·영상 소개 선택으로 계속" onPress={() => router.replace(destination as never)} /> : document ? <Button title={pending ? "같은 신청 저장 다시 확인" : receipt?.profile_pending ? "동의하고 가입·신청하기" : "동의하고 신청하기"} disabled={!pending && (document.closed || !checked.every(Boolean) || !name.trim() || !validPhone(phone) || !validEmail(email) || videoCount < 1)} onPress={save} /> : <Button title="참여 안내 다시 불러오기" onPress={load} />}
    {!busy ? <Button kind="ghost" title={pending ? "확인은 나중에 하고 앱으로 돌아가기" : "참여 동의 없이 앱으로 돌아가기"} onPress={() => router.replace(consentDestination(next) as never)} /> : null}
    {!document ? <Button kind="ghost" title="로그인 화면으로" onPress={() => router.push(`/login?next=${encodeURIComponent("/participation")}` as never)} /> : null}
  </ScrollView></KeyboardSafe></SafeAreaView>;
}
function validPhone(value: string): boolean { return /^[0-9+() -]{9,24}$/.test(value) && value.replace(/[^0-9]/g, "").length >= 9 && value.replace(/[^0-9]/g, "").length <= 15; }
function validEmail(value: string): boolean { return value.length <= 254 && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value); }
