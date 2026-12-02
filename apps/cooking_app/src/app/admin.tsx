// 리워드 운영 (S15P31E109-510, operator side of the 484 server /admin/rewards/*). Opens from 설정 only for a login with the
// ADMIN role (the team's shared operator login); the server answers 403 to everyone else, so this page shows nothing to them.
// Four parts: 심사 (approve/reject/revoke offered videos), 받기 (account·adult checks and payout approval), 추가 리워드
// (grant after checking the evidence, revoke), 운영 (new campaign, run the daily jobs now, check the books).
// Every decision is kept by the server as "admin:<owner>" with its reason; nothing here computes money.
import * as Crypto from "expo-crypto";
import { useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { Linking, Platform, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { BackBar, Button, Chip, toast } from "../components/ui";
import * as Svc from "../lib/appsvc";
import { PAYOUT_LABEL, STATE_LABEL, won } from "../lib/cashpoints";
import { pointText } from "../lib/timepoints";
import {
  adminError, BONUS_KINDS, bonusBody, bonusKindLabel, bonusProblems, CAMPAIGN_DEFAULTS, campaignBody, campaignCost, campaignProblems, checkLine, PAYOUT_TABS, payoutLine,
  type AdminBonus, type AdminPayout, type BonusForm, type CampaignForm, type Evidence, type Reconcile, type ReviewRow,
} from "../lib/rewardadmin";
import { C, s } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";

type Tab = "review" | "payout" | "bonus" | "ops";
const TABS: [Tab, string][] = [["review", "심사"], ["payout", "받기"], ["bonus", "추가 리워드"], ["ops", "운영"]];
const when = (iso?: string | null) => {
  if (!iso) return "";
  const d = new Date(iso);
  return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};
const short = (id: string) => id.slice(0, 8);

export default function Admin() {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>("review");
  const [allowed, setAllowed] = useState<boolean | null>(null);
  useEffect(() => { Svc.isRewardAdmin().then(setAllowed); }, []);
  const back = () => (router.canGoBack() ? router.back() : router.replace("/settings"));
  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <KeyboardSafe><ScrollView contentContainerStyle={[s.page, { paddingTop: 8 }]} keyboardShouldPersistTaps="handled">
        {/* S15P31E109-894: the shared "← 화면 이름" bar, like every other pushed screen */}
        <BackBar title="리워드 운영" onBack={back} />
        {allowed === null ? <Text style={st.note}>운영자 권한을 확인하는 중…</Text>
          : !allowed ? (
            <View style={[s.card, { gap: 6 }]}>
              <Text style={st.h}>운영자만 볼 수 있어요</Text>
              <Text style={st.note}>팀 운영자 계정으로 로그인했는지, 서버의 리워드 기능이 켜져 있는지 확인해 주세요.</Text>
            </View>
          ) : (
            <>
              <View style={[s.row, { gap: 6, flexWrap: "wrap" }]} accessibilityRole="tablist">
                {TABS.map(([k, label]) => <Chip key={k} label={label} on={tab === k} onPress={() => setTab(k)} />)}
              </View>
              {tab === "review" ? <ReviewPart /> : tab === "payout" ? <PayoutPart /> : tab === "bonus" ? <BonusPart /> : <OpsPart />}
            </>
          )}
      </ScrollView></KeyboardSafe>
    </SafeAreaView>
  );
}

// a list read from the server, read again after every decision
function useList<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const reload = useCallback(() => { setErr(""); return load().then(setData, (e) => { setData(null); setErr(adminError(e)); }); }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { data, err, reload };
}

// a reason box that appears under a row when a decision needs one (거절·취소·회수·확인 기록)
function ReasonBox({ title, confirm, onSubmit, onClose }: { title: string; confirm: string; onSubmit: (reason: string) => Promise<void>; onClose: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const ok = text.trim().length >= 2 && text.trim().length <= 200;
  return (
    <View style={{ gap: 8 }}>
      <TextInput style={s.input} placeholderTextColor={C.hint} placeholder={title} value={text} onChangeText={setText} maxLength={200} accessibilityLabel={title} />
      <View style={[s.row, { gap: 8 }]}>
        <Button small title={busy ? "처리하는 중…" : confirm} disabled={!ok || busy} onPress={async () => { setBusy(true); try { await onSubmit(text.trim()); } finally { setBusy(false); } }} />
        <Button small kind="ghost" title="닫기" onPress={onClose} />
      </View>
    </View>
  );
}

// ---------- 심사 ----------
function ReviewPart() {
  const { data, err, reload } = useList<ReviewRow[]>(Svc.adminReview, []);
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [sheet, ask] = useConfirmSheet();
  async function approve(r: ReviewRow) {
    if (!(await ask({ title: `${r.nickname}님의 ${r.dish || "요리"} 영상을 승인할까요?`, body: "포인트가 확정 대기로 들어가요.\n보류 기간이 지나면 받을 수 있어요.", confirm: "승인", icon: "checkmark-circle-outline", tone: "brand" }))) return;
    setBusy(r.submission_id);
    // S15P31E109-839: a points-per-hour campaign answers points null and time_points (the video's length in p, no 원)
    try { const x = await Svc.adminApprove(r.submission_id) as { points: number | null; time_points?: number | string | null }; toast(`승인했어요 · ${x.time_points != null ? pointText(Number(x.time_points)) : won(x.points ?? 0)}`); await reload(); }
    catch (e) { toast(adminError(e), { tone: "error" }); }
    finally { setBusy(null); }
  }
  async function reject(r: ReviewRow, reason: string) {
    try { await Svc.adminReject(r.submission_id, reason); toast("지급하지 않기로 했어요"); setOpen(null); await reload(); }
    catch (e) { toast(adminError(e), { tone: "error" }); }
  }
  return (
    <View style={{ gap: 10 }}>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={st.h}>심사 기다리는 영상 {data ? `${data.length}건` : ""}</Text>
        <Button small kind="ghost" title="새로 읽기" icon="refresh" onPress={reload} />
      </View>
      {err ? <Text style={st.err}>{err}</Text> : null}
      {data && !data.length ? <Text style={st.note}>심사할 영상이 없어요.</Text> : null}
      {data?.map((r) => (
        <View key={r.submission_id} style={st.item}>
          <Text style={st.title}>{r.dish || "요리"} · {r.nickname}</Text>
          <Text style={st.note}>{when(r.submitted_at)} 신청 · {r.duration_s != null ? `${Math.round(Number(r.duration_s))}초` : "길이 모름"} · 캠페인 {r.campaign_id}</Text>
          {r.checks.map((c) => (
            <Text key={c.name} style={[st.check, !c.passed && { color: "#c8443a", fontWeight: "700" }]}>{checkLine(c)}</Text>
          ))}
          <Text style={st.mono} selectable>신청 {r.submission_id}{r.request_id ? `\n영상 요청 ${r.request_id}` : ""}</Text>
          {open === r.submission_id ? (
            <ReasonBox title="지급하지 않는 이유 (사용자 기록에 남아요)" confirm="지급 안 함" onSubmit={(t) => reject(r, t)} onClose={() => setOpen(null)} />
          ) : (
            <View style={[s.row, { gap: 8 }]}>
              <Button small title={busy === r.submission_id ? "승인하는 중…" : "승인"} icon="checkmark" disabled={busy !== null} onPress={() => approve(r)} />
              <Button small kind="ghost" title="지급 안 함" onPress={() => setOpen(r.submission_id)} />
            </View>
          )}
        </View>
      ))}
      <RevokeBox />
      {sheet}
    </View>
  );
}

// an approved video found later to be someone else's (or a screen recording): take the points back by its submission ID
function RevokeBox() {
  const [id, setId] = useState("");
  const [open, setOpen] = useState(false);
  return (
    <View style={[s.card, { gap: 8 }]}>
      <Text style={st.h}>승인한 영상 취소</Text>
      <Text style={st.note}>남의 영상·화면 녹화 등이 나중에 확인되면 신청 ID로 포인트를 회수해요.</Text>
      <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="신청 ID (submission_id)" value={id} onChangeText={(t) => { setId(t.trim()); setOpen(false); }} autoCapitalize="none" accessibilityLabel="취소할 신청 ID" />
      {open ? (
        <ReasonBox title="취소 이유" confirm="포인트 회수" onClose={() => setOpen(false)} onSubmit={async (reason) => {
          try { await Svc.adminRevoke(id, reason); toast("취소하고 포인트를 회수했어요"); setId(""); setOpen(false); }
          catch (e) { toast(adminError(e), { tone: "error" }); }
        }} />
      ) : <Button small kind="ghost" title="취소하기" disabled={id.length < 36} onPress={() => setOpen(true)} style={{ alignSelf: "flex-start" }} />}
    </View>
  );
}

// ---------- 받기 ----------
function PayoutPart() {
  const [state, setState] = useState("requested");
  const { data, err, reload } = useList<AdminPayout[]>(() => Svc.adminPayouts(state), [state]);
  const [busy, setBusy] = useState<string | null>(null);
  const [verifying, setVerifying] = useState<string | null>(null);
  const [sheet, ask] = useConfirmSheet();
  async function decide(p: AdminPayout, to: "approve" | "cancel") {
    const yes = await ask(to === "approve"
      ? { title: `${won(p.amount)} 보내기를 승인할까요?`, body: "다음 보내기 작업 때 지급사로 보내요.", confirm: "승인", icon: "cash-outline", tone: "brand" }
      : { title: "이 받기 신청을 취소할까요?", body: "포인트는 사용자에게 돌아가요.", confirm: "취소", icon: "close-circle-outline" });
    if (!yes) return;
    setBusy(p.payout_id);
    try { await Svc.adminPayoutState(p.payout_id, to); toast(to === "approve" ? "승인했어요" : "취소했어요"); await reload(); }
    catch (e) { toast(adminError(e), { tone: "error" }); }
    finally { setBusy(null); }
  }
  return (
    <View style={{ gap: 10 }}>
      <View style={[s.row, { gap: 6, flexWrap: "wrap" }]}>
        {PAYOUT_TABS.map(([k, label]) => <Chip key={k} label={label} on={state === k} onPress={() => setState(k)} />)}
      </View>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={st.h}>{PAYOUT_TABS.find(([k]) => k === state)?.[1]} {data ? `${data.length}건` : ""}</Text>
        <Button small kind="ghost" title="새로 읽기" icon="refresh" onPress={reload} />
      </View>
      {err ? <Text style={st.err}>{err}</Text> : null}
      {data && !data.length ? <Text style={st.note}>해당하는 받기 신청이 없어요.</Text> : null}
      {data?.map((p) => (
        <View key={p.payout_id} style={st.item}>
          <Text style={st.title}>{payoutLine(p)}</Text>
          <Text style={st.note}>{when(p.requested_at)} 신청 · {PAYOUT_LABEL[p.state] ?? p.state}{p.settled_at ? ` · ${when(p.settled_at)} 끝남` : ""}{p.failure_code ? ` · ${p.failure_code}` : ""}</Text>
          <Text style={st.mono} selectable>사용자 {p.user_id}{"\n"}받기 {p.payout_id}{p.provider_ref ? `\n지급사 ${p.provider ?? ""} ${p.provider_ref}` : ""}</Text>
          {state === "requested" ? (
            verifying === p.user_id ? (
              <VerifyBox userId={p.user_id} onDone={() => { setVerifying(null); reload(); }} onClose={() => setVerifying(null)} />
            ) : (
              <View style={[s.row, { gap: 8, flexWrap: "wrap" }]}>
                <Button small title={busy === p.payout_id ? "처리하는 중…" : "승인"} icon="checkmark" disabled={busy !== null} onPress={() => decide(p, "approve")} />
                <Button small kind="ghost" title="계좌·성인 확인 기록" onPress={() => setVerifying(p.user_id)} />
                <Button small kind="ghost" title="취소" disabled={busy !== null} onPress={() => decide(p, "cancel")} />
              </View>
            )
          ) : state === "approved" ? (
            <Button small kind="ghost" title="취소" disabled={busy !== null} onPress={() => decide(p, "cancel")} style={{ alignSelf: "flex-start" }} />
          ) : null}
        </View>
      ))}
      <Text style={st.note}>계좌 등록만 하고 아직 받기를 신청하지 않은 사람은 사용자 ID로 확인을 기록할 수 있어요.</Text>
      <VerifyById />
      {sheet}
    </View>
  );
}

// until an identity provider is connected the operator records the account (own name) and adult checks by hand
function VerifyBox({ userId, onDone, onClose }: { userId: string; onDone: () => void; onClose: () => void }) {
  const [account, setAccount] = useState(true);
  const [adult, setAdult] = useState(true);
  return (
    <View style={{ gap: 8 }}>
      <View style={[s.row, { gap: 6 }]}>
        <Chip label="본인 계좌 확인" on={account} onPress={() => setAccount(!account)} />
        <Chip label="성인 확인" on={adult} onPress={() => setAdult(!adult)} />
      </View>
      <ReasonBox title="무엇으로 확인했는지 (예: 신분증·통장 사본 대조)" confirm="확인 기록" onClose={onClose} onSubmit={async (reason) => {
        if (!account && !adult) { toast("확인한 항목을 하나 이상 골라 주세요", { tone: "error" }); return; }
        try {
          const x = await Svc.adminVerify(userId, account, adult, reason);
          toast(`기록했어요 · 계좌 ${x.account_verified ? "확인" : "미확인"} · 성인 ${x.adult_verified ? "확인" : "미확인"}`);
          onDone();
        } catch (e) { toast(adminError(e), { tone: "error" }); }
      }} />
    </View>
  );
}
function VerifyById() {
  const [id, setId] = useState("");
  const [open, setOpen] = useState(false);
  return (
    <View style={[s.card, { gap: 8 }]}>
      <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="사용자 ID (UUID)" value={id} onChangeText={(t) => { setId(t.trim()); setOpen(false); }} autoCapitalize="none" accessibilityLabel="확인을 기록할 사용자 ID" />
      {open ? <VerifyBox userId={id} onDone={() => { setOpen(false); setId(""); }} onClose={() => setOpen(false)} />
        : <Button small kind="ghost" title="확인 기록하기" disabled={id.length < 36} onPress={() => setOpen(true)} style={{ alignSelf: "flex-start" }} />}
    </View>
  );
}

// ---------- 추가 리워드 ----------
const EMPTY_BONUS: BonusForm = { user_id: "", kind: "", achievement_key: "", evidence_url: "", evidence_metric: "", evidence_note: "", points: "" };
function BonusPart() {
  const [state, setState] = useState("approved");
  const { data, err, reload } = useList<AdminBonus[]>(() => Svc.adminBonuses(state), [state]);
  const [f, setF] = useState<BonusForm>(EMPTY_BONUS);
  const [ev, setEv] = useState<Evidence | null>(null);
  const [evErr, setEvErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [revoking, setRevoking] = useState<string | null>(null);
  // one ID per filled-in form: pressing again after a lost answer gets the first grant back instead of a second one
  const grantId = useRef<string | null>(null);
  const set = (k: keyof BonusForm) => (v: string) => { grantId.current = null; setF({ ...f, [k]: v }); };
  const problems = bonusProblems(f);
  async function lookup() {
    setEv(null); setEvErr("");
    try { setEv(await Svc.adminEvidence(f.user_id.trim())); } catch (e) { setEvErr(adminError(e)); }
  }
  async function grant() {
    if (problems.length || busy) return;
    grantId.current ??= Crypto.randomUUID();
    setBusy(true);
    try {
      await Svc.adminGrantBonus(bonusBody(f, grantId.current));
      toast(`${bonusKindLabel(f.kind)} ${won(Number(f.points))}을 줬어요`);
      grantId.current = null; setF(EMPTY_BONUS); setEv(null); await reload();
    } catch (e) {
      const x = e as { code?: string };
      if (x.code) grantId.current = null;   // a definite refusal ends this attempt; no answer keeps the ID for a retry
      toast(adminError(e), { tone: "error" });
    } finally { setBusy(false); }
  }
  return (
    <View style={{ gap: 10 }}>
      <View style={[s.card, { gap: 8 }]}>
        <Text style={st.h}>추가 리워드 주기</Text>
        <Text style={st.note}>금액과 조건은 아직 팀이 정하지 않았어요. 근거를 확인한 뒤 직접 넣어 주세요. 한 사람·종류·달성 구분마다 한 번만 줄 수 있어요.</Text>
        <View style={[s.row, { gap: 8 }]}>
          <TextInput style={[s.input, { flex: 1 }]} placeholderTextColor={C.hint} placeholder="받을 사람 사용자 ID (UUID)" value={f.user_id} onChangeText={set("user_id")} autoCapitalize="none" accessibilityLabel="받을 사람 사용자 ID" />
          <Button small kind="ghost" title="근거 보기" disabled={f.user_id.trim().length < 36} onPress={lookup} />
        </View>
        {evErr ? <Text style={st.err}>{evErr}</Text> : null}
        {ev ? (
          <View style={st.evidence}>
            <Text style={st.check}>가장 긴 연속 기록 {ev.best_streak_days}일 · 최근 기록한 날 {ev.recent_record_days.length}일</Text>
            <Text style={st.check}>다른 곳에 게시한 글 {ev.published_posts.length}개{ev.community_metric == null ? " · 커뮤니티 인기 자료 없음" : ` · 커뮤니티 ${ev.community_metric}`}</Text>
            {ev.published_posts.slice(0, 5).map((p, i) => (
              <Text key={i} style={[st.check, p.target_url && st.linkText]} onPress={p.target_url ? () => Linking.openURL(p.target_url!) : undefined} numberOfLines={1}>
                {p.provider} · {when(p.created_at)}{p.target_url ? ` · ${p.target_url}` : ""}
              </Text>
            ))}
            {ev.bonuses.length ? <Text style={st.check}>이미 준 추가 리워드: {ev.bonuses.map((b) => `${bonusKindLabel(b.kind)}(${b.achievement_key}) ${won(b.points)} ${STATE_LABEL[b.state] ?? b.state}`).join(", ")}</Text> : null}
          </View>
        ) : null}
        <View style={[s.row, { gap: 6, flexWrap: "wrap" }]}>
          {BONUS_KINDS.map((k) => <Chip key={k} label={bonusKindLabel(k)} on={f.kind === k} onPress={() => set("kind")(k)} />)}
        </View>
        <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="달성 구분 (예: 2026-11-03~09, 게시글 주소)" value={f.achievement_key} onChangeText={set("achievement_key")} maxLength={200} accessibilityLabel="달성 구분" />
        <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="근거 주소 https:// (선택)" value={f.evidence_url} onChangeText={set("evidence_url")} autoCapitalize="none" keyboardType="url" accessibilityLabel="근거 주소" />
        <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="근거 수치, 예: 조회수 (선택)" value={f.evidence_metric} onChangeText={set("evidence_metric")} keyboardType="number-pad" accessibilityLabel="근거 수치" />
        <TextInput style={[s.input, { minHeight: 72 }]} placeholderTextColor={C.hint} placeholder="무엇을 확인했는지 (사용자에게는 보이지 않아요)" value={f.evidence_note} onChangeText={set("evidence_note")} maxLength={500} multiline accessibilityLabel="확인 내용" />
        <TextInput style={s.input} placeholderTextColor={C.hint} placeholder="포인트 (1~50,000)" value={f.points} onChangeText={set("points")} keyboardType="number-pad" accessibilityLabel="줄 포인트" />
        {f.user_id || f.kind || f.points ? problems.map((p) => <Text key={p} style={[st.check, { color: C.brandInk }]}>· {p}</Text>) : null}
        <Button title={busy ? "주는 중…" : "추가 리워드 주기"} icon="gift-outline" disabled={!!problems.length || busy} onPress={grant} />
      </View>
      <View style={[s.row, { gap: 6, flexWrap: "wrap" }]}>
        {[["approved", "확정 대기"], ["released", "받을 수 있음"], ["revoked", "취소됨"]].map(([k, label]) => <Chip key={k} label={label} on={state === k} onPress={() => setState(k)} />)}
      </View>
      {err ? <Text style={st.err}>{err}</Text> : null}
      {data && !data.length ? <Text style={st.note}>해당하는 추가 리워드가 없어요.</Text> : null}
      {data?.map((b) => (
        <View key={b.bonus_id} style={st.item}>
          <Text style={st.title}>{bonusKindLabel(b.kind)} · {b.nickname} · {won(b.points)}</Text>
          <Text style={st.note}>{b.achievement_key} · {when(b.decided_at)} {b.decided_by}{b.release_after ? ` · ${when(b.release_after)} 확정` : ""}</Text>
          <Text style={st.check}>{b.evidence_note}{b.evidence_metric != null ? ` · 수치 ${b.evidence_metric}` : ""}</Text>
          {b.evidence_url ? <Text style={[st.check, st.linkText]} numberOfLines={1} onPress={() => Linking.openURL(b.evidence_url!)}>{b.evidence_url}</Text> : null}
          {b.state === "approved" || b.state === "released" ? (
            revoking === b.bonus_id ? (
              <ReasonBox title="회수 이유" confirm="회수" onClose={() => setRevoking(null)} onSubmit={async (reason) => {
                try { await Svc.adminRevokeBonus(b.bonus_id, reason); toast("회수했어요"); setRevoking(null); await reload(); }
                catch (e) { toast(adminError(e), { tone: "error" }); }
              }} />
            ) : <Button small kind="ghost" title="회수" onPress={() => setRevoking(b.bonus_id)} style={{ alignSelf: "flex-start" }} />
          ) : null}
        </View>
      ))}
    </View>
  );
}

// ---------- 운영 ----------
const EMPTY_CAMPAIGN: CampaignForm = { id: "", rules_version: "", base_points: "", budget: "", starts_at: "", ends_at: "", ...CAMPAIGN_DEFAULTS };
function OpsPart() {
  const [rec, setRec] = useState<Reconcile | null>(null);
  const [recErr, setRecErr] = useState("");
  const [jobMsg, setJobMsg] = useState("");
  const [busy, setBusy] = useState("");
  const [f, setF] = useState<CampaignForm>(EMPTY_CAMPAIGN);
  const [sheet, ask] = useConfirmSheet();
  const problems = campaignProblems(f);
  const cost = campaignCost(f);
  const check =() => { setRecErr(""); Svc.adminReconcile().then(setRec, (e) => { setRec(null); setRecErr(adminError(e)); }); };
  useEffect(check, []);
  async function job(kind: "release" | "send") {
    setBusy(kind); setJobMsg("");
    try {
      if (kind === "release") { const x = await Svc.adminReleaseDue(); setJobMsg(`확정 처리: ${Object.entries(x).map(([k, v]) => `${k} ${v}`).join(", ") || "없음"}`); }
      else { const x = await Svc.adminSendApproved(); setJobMsg(`지급사로 보냄: ${x.sent}건`); }
      check();
    } catch (e) { setJobMsg(adminError(e)); }
    finally { setBusy(""); }
  }
  async function create() {
    if (problems.length || busy) return;
    if (!(await ask({ title: `캠페인 ${f.id.trim()}을 만들까요?`, body: `영상 한 편 ${won(Number(f.base_points))} · 예산 ${won(Number(f.budget))}\n회사가 내는 돈은 예산을 넘지 않아요.\n${f.starts_at} ~ ${f.ends_at} (끝나는 날까지 낼 수 있어요)\n만든 뒤에는 기준을 바꿀 수 없어요(새 캠페인으로 바꿔요).`, confirm: "만들기", icon: "flag-outline", tone: "brand" }))) return;
    setBusy("campaign");
    try { await Svc.adminCampaign(campaignBody(f)); toast("캠페인을 만들었어요"); setF(EMPTY_CAMPAIGN); }
    catch (e) { toast(adminError(e), { tone: "error" }); }
    finally { setBusy(""); }
  }
  // the name sits above each box, so a filled-in box (1, 4, 7) still says what it is
  const field = (k: keyof CampaignForm, label: string, ph: string, num?: boolean) => (
    <View style={{ gap: 4 }}>
      <Text style={st.label}>{label}</Text>
      <TextInput style={s.input} placeholderTextColor={C.hint} placeholder={ph} value={f[k]} onChangeText={(v) => setF({ ...f, [k]: v })} autoCapitalize="none"
        keyboardType={num ? "number-pad" : "default"} accessibilityLabel={label} />
    </View>
  );
  return (
    <View style={{ gap: 10 }}>
      <View style={[s.card, { gap: 8 }]}>
        <View style={[s.row, { justifyContent: "space-between" }]}>
          <Text style={st.h}>장부 대사</Text>
          <Button small kind="ghost" title="다시 확인" icon="refresh" onPress={check} />
        </View>
        {recErr ? <Text style={st.err}>{recErr}</Text> : !rec ? <Text style={st.note}>확인하는 중…</Text> : (
          <>
            <Text style={[st.title, { color: rec.ok ? C.green : "#c8443a" }]}>{rec.ok ? "원장과 잔액이 맞아요" : `맞지 않는 사용자 ${rec.mismatches.length}명`}</Text>
            {rec.mismatches.slice(0, 10).map((m, i) => <Text key={i} style={st.mono} selectable>{JSON.stringify(m)}</Text>)}
            {rec.stuck_sending.length ? <Text style={st.err}>1시간 넘게 보내는 중인 받기 {rec.stuck_sending.length}건: {rec.stuck_sending.map((x) => short(x.payout_id)).join(", ")}</Text> : <Text style={st.note}>멈춘 보내기 없음</Text>}
          </>
        )}
      </View>
      <View style={[s.card, { gap: 8 }]}>
        <Text style={st.h}>매일 작업 지금 실행</Text>
        <Text style={st.note}>서버가 매일 자동으로 해요. 시연·점검 때만 눌러 주세요.</Text>
        <View style={[s.row, { gap: 8, flexWrap: "wrap" }]}>
          <Button small title={busy === "release" ? "처리하는 중…" : "보류 끝난 포인트 확정"} disabled={!!busy} onPress={() => job("release")} />
          <Button small kind="ghost" title={busy === "send" ? "보내는 중…" : "승인한 받기 보내기"} disabled={!!busy} onPress={() => job("send")} />
        </View>
        {jobMsg ? <Text style={st.check}>{jobMsg}</Text> : null}
      </View>
      <View style={[s.card, { gap: 8 }]}>
        <Text style={st.h}>새 캠페인</Text>
        <Text style={st.note}>캠페인은 기준을 고정해요. 금액·기간을 바꾸려면 새 캠페인을 만들어요. 전체 예산이 회사가 낼 수 있는 최대 금액이고, 다 쓰이면 서버가 더 주지 않아요. 영상 한 편 금액은 팀이 정한 값을 넣어 주세요.</Text>
        {field("id", "캠페인 ID", "예: 2026-11-basic")}
        {field("rules_version", "기준 버전", "예: v1")}
        {field("base_points", "영상 한 편 포인트 (팀 결정값)", "숫자만", true)}
        {field("budget", "전체 예산 (원) = 최대 지급액", "숫자만", true)}
        <View style={[s.row, { gap: 8, alignItems: "flex-start" }]}>
          <View style={{ flex: 1 }}>{field("daily_cap", "하루 한도 (편)", "1", true)}</View>
          <View style={{ flex: 1 }}>{field("monthly_cap", "한 달 한도 (편)", "4", true)}</View>
        </View>
        {cost ? (
          <View style={st.evidence} accessibilityLabel="이 캠페인의 최대 비용">
            <Text style={[st.check, { fontWeight: "700", color: C.ink }]}>최대 지급 {won(cost.budget)} · 영상 최대 {cost.maxVideos.toLocaleString("ko-KR")}편</Text>
            <Text style={st.check}>한 사람이 한 달에 받을 수 있는 기본 리워드는 최대 {won(cost.perPersonMonth)}이에요(추가 리워드는 따로, 같은 예산에서 나가요).</Text>
          </View>
        ) : null}
        <View style={[s.row, { gap: 8, alignItems: "flex-start" }]}>
          <View style={{ flex: 1 }}>{field("starts_at", "시작일", "2026-11-10")}</View>
          <View style={{ flex: 1 }}>{field("ends_at", "끝나는 날(이 날까지)", "2026-12-31")}</View>
        </View>
        {field("hold_days", "승인 뒤 확정까지 기다리는 날", "7", true)}
        {f.id || f.budget || f.starts_at ? problems.map((p) => <Text key={p} style={[st.check, { color: C.brandInk }]}>· {p}</Text>) : null}
        <Button title={busy === "campaign" ? "만드는 중…" : "캠페인 만들기"} icon="flag-outline" disabled={!!problems.length || !!busy} onPress={create} />
      </View>
      {sheet}
    </View>
  );
}

const st = StyleSheet.create({
  h: { fontSize: 18, fontWeight: "700", color: C.ink },
  label: { fontSize: 14, fontWeight: "600", color: C.ink2 },
  title: { fontSize: 17, fontWeight: "700", color: C.ink },
  note: { fontSize: 15, lineHeight: 21, color: C.ink2 },
  check: { fontSize: 15, lineHeight: 21, color: C.ink2 },
  err: { fontSize: 15, fontWeight: "700", color: "#c8443a" },
  mono: { fontSize: 12, lineHeight: 17, color: C.ink3, fontFamily: Platform.OS === "web" ? "monospace" : undefined },
  item: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 16, padding: 14, gap: 6 },
  evidence: { backgroundColor: C.sunk, borderRadius: 12, padding: 10, gap: 4 },
  linkText: { color: C.brandInk, textDecorationLine: "underline" },
});
