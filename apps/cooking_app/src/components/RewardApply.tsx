// 리워드 신청 (S15P31E109-510, handed over from 484): saved records that have not been offered yet, each with what the app
// 업로드·영상 길이·단계 확인을 먼저 살피고 나머지 조건은 서버가 판정한다.
// Lives on the 내 포인트 page, and on the recipe card for that one record.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import * as Crypto from "expo-crypto";
import { StyleSheet, Text, View } from "react-native";
import { submitRewardV2 } from "../lib/rewardParticipation";
import { clearEvaluationPending, clearEvaluationSubmission, confirmEvaluationSubmission, evaluationOwner, evaluationStatus, prepareEvaluationSubmission, pendingV2Submissions, readEvaluationSubmission, sendEvaluation, startEvaluationSubmission, syncEvaluationSteps, verifyEvaluationPending, type EvaluationSubmissionMarker } from "../lib/upload";
import { evaluationKey, evaluationRunning, evaluationUncertain, evaluationVersion, runEvaluation, setEvaluationUncertain, subscribeEvaluation, type EvaluationGuard } from "../lib/evaluationGuard";
import * as Store from "../lib/store";
import { useApp } from "../lib/state";
import { flushRatings, savedQuality } from "../lib/rating";
import { completeQuality } from "../lib/qualityRequired";
import { applyChecks, failedGates, rewardError, won, type Campaign, type RewardSubmitted } from "../lib/cashpoints";
import { dayLabel } from "../lib/domain";
import { C, s } from "../lib/theme";
import type { Rec } from "../lib/types";
import { Button, Icon, toast } from "./ui";
import { TimeApplyEstimate, TimeApplyIntro } from "./TimeApply";
import { DEFAULT_POINTS_PER_HOUR, isTimeCampaign } from "../lib/timepoints";

function fingerprint(r: Rec): string { return JSON.stringify({requestId:r.upload?.request_id ?? null,duration:r.duration,steps:r.steps,readId:r.readId ?? null,confirmMode:r.confirmMode ?? null}); }
export function RewardApply({ records, campaign, submitted, screenedOut = new Set<string>(), onDone }: { records: Rec[]; campaign: Campaign | null | undefined; submitted: Set<string>; screenedOut?: Set<string>; onDone: () => void }) {
  const { updateRecordIf } = useApp();
  const [busy, setBusy] = useState<string | null>(null);
  const [ownerId, setOwnerId] = useState<string | null>(null);
  const [result, setResult] = useState<Record<string, string>>({});
  const [known, setKnown] = useState<Record<string, boolean>>({});
  const [markers, setMarkers] = useState<Record<string, EvaluationSubmissionMarker | null>>({});
  const [previous, setPrevious] = useState<EvaluationSubmissionMarker[]>([]);
  const [previousError, setPreviousError] = useState("");
  const [scanning, setScanning] = useState(false);
  const scanEpoch = useRef(0);
  const sending = useRef<number | null>(null), sequence = useRef(0), mounted = useRef(false), viewEpoch = useRef(0);
  useSyncExternalStore(subscribeEvaluation, evaluationVersion, evaluationVersion);
  const campaignId = campaign?.id || "";
  const list = records.filter((r) => !r.sample && !submitted.has(r.id)).slice().reverse();
  const ids = list.map(r => r.id).join("|");
  // 같은 기록은 모집이 바뀌더라도 이전 작업이 끝나기 전 겹쳐 실행하지 않는다.
  const keyFor = (id: string) => evaluationKey(id,"");
  const uploadKey = (id: string) => evaluationKey(id,campaignId)+":upload";
  const submitKey = (id: string) => evaluationKey(id,campaignId)+":submit";
  const scoped = (g: EvaluationGuard, epoch: number): EvaluationGuard => ({
    limit: ms => g.limit(ms),
    active: () => g.active() && mounted.current && viewEpoch.current===epoch,
    check: () => { g.check(); if (!mounted.current || viewEpoch.current!==epoch) throw new Error("화면이 바뀌어 작업을 중단했어요."); },
  });
  const check = (g: EvaluationGuard) => g.check();
  async function inspect(r: Rec, epoch = viewEpoch.current) {
    const id=r.id, key=keyFor(id);
    setKnown(m=>({...m,[id]:false}));
    try {
      const value=await runEvaluation(key,10000,async base=>{
        const g=scoped(base,epoch); check(g);
        const owner=await evaluationOwner(()=>check(g)); check(g); g.limit(10000);
        const raw=await verifyEvaluationPending(id,campaignId,()=>check(g)); check(g); g.limit(10000);
        const marker=await readEvaluationSubmission(id,campaignId); check(g);
        if(marker && marker.ownerId!==owner) throw new Error("원래 계정으로 로그인한 뒤 확인해 주세요.");
        let needsSave=evaluationUncertain(uploadKey(id));
        if(raw) { const p=JSON.parse(raw); needsSave=needsSave || p.phase==="requested"; }
        return {owner,needsSave,marker};
      });
      if(!mounted.current || viewEpoch.current!==epoch)return;
      setOwnerId(value.owner); setMarkers(m=>({...m,[id]:value.marker}));
      setEvaluationUncertain(uploadKey(id),value.needsSave); setEvaluationUncertain(submitKey(id),!!value.marker);
      setKnown(m=>({...m,[id]:true})); setResult(m=>({...m,[id]:""}));
    } catch(e) { if(mounted.current && viewEpoch.current===epoch) setResult(m=>({...m,[id]:safeError(e,"저장 상태를 확인하지 못했어요.")})); }
  }
  useEffect(()=> { mounted.current=true; const epoch=++viewEpoch.current; sending.current=null; setBusy(null); setKnown({});
    if(campaignId) for(const r of list) void inspect(r,epoch);
    return ()=>{ if(viewEpoch.current===epoch) { viewEpoch.current++; mounted.current=false; sending.current=null; } };
  // 목록 식별자가 바뀔 때만 확인한다. 각 실행은 전역 장벽으로 보호된다.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  },[campaignId,ids]);
  async function scanPrevious() {
    const epoch=++scanEpoch.current; setScanning(true); setPreviousError(""); setPrevious([]);
    try {
      const rows=await runEvaluation("v2-submission-scan",10000,async g=>{
        const found=await pendingV2Submissions(records.filter(r=>!r.sample).map(r=>r.id)); g.check(); return found;
      });
      if(mounted.current && scanEpoch.current===epoch) setPrevious(rows.filter(x=>x.campaignId!==campaignId));
    } catch {
      if(mounted.current && scanEpoch.current===epoch) setPreviousError("이전 신청 상태를 확인하지 못했어요. 다시 확인해 주세요.");
    } finally { if(mounted.current && scanEpoch.current===epoch) setScanning(false); }
  }
  useEffect(()=>{ void scanPrevious(); return ()=>{scanEpoch.current++;}; },[campaignId,ids]);
  async function retryPrevious(marker: EvaluationSubmissionMarker) { await perform(marker.recordId,async g=>{
    const owner=await evaluationOwner(()=>check(g)); check(g);
    if(owner!==marker.ownerId) throw new Error("원래 계정으로 다시 확인해 주세요");
    const saved=await readEvaluationSubmission(marker.recordId,marker.campaignId); check(g);
    if(!saved || saved.actionId!==marker.actionId || saved.ownerId!==owner || saved.phase!=="started" || saved.protocol!=="v2") throw new Error("신청 상태가 바뀌었어요. 다시 확인해 주세요.");
    g.limit(20000); const x=await submitRewardV2(saved.recordId,saved.campaignId,saved.actionId,owner,true,{requestId:saved.requestId ?? "",stepRevision:saved.stepRevision ?? 0},{check:()=>check(g)}); check(g);
    if(x.submission_id!==saved.actionId || typeof x.state!=="string") throw new Error("신청 결과를 확인하지 못했어요.");
    if(await evaluationOwner(()=>check(g))!==owner) throw new Error("원래 계정으로 다시 확인해 주세요"); check(g);
    g.limit(10000); await confirmEvaluationSubmission(saved,x.submission_id,x.state,()=>!g.active()); check(g);
    setPrevious(v=>v.filter(x=>x.actionId!==saved.actionId)); onDone();
  }); }
  const previousView=previousError || previous.length ? <View style={{gap:10}}>{previousError ? <><Text style={st.check} accessibilityRole="alert">{previousError}</Text><Button title="이전 신청 다시 확인" disabled={scanning} onPress={scanPrevious} /></> : null}{previous.length ? <><Text style={st.note}>이전 모집의 신청 응답을 확인하지 못했어요. 신청 당시 영상과 단계로 다시 보내며, 이전 요청이 접수되지 않았다면 이번에 신청될 수 있어요.</Text>{previous.map(m=><View key={m.actionId} style={st.item}><Text style={st.check}>{records.find(r=>r.id===m.recordId)?.dish ?? "요리 기록"} · 이전 모집 {m.campaignId}</Text><Button title="같은 신청 다시 보내기" disabled={busy!==null || evaluationRunning(keyFor(m.recordId))} onPress={()=>retryPrevious(m)} />{result[m.recordId] ? <Text style={st.check}>{result[m.recordId]}</Text> : null}</View>)}</> : null}</View> : null;
  if (!campaign) return <View style={{gap:10}}>{previousView}<Text style={st.note}>지금은 리워드를 받는 기간이 아니에요.</Text></View>;
  if (campaign.consent_basis !== "recruitment_only") return <View style={{gap:10}}>{previousView}<Text style={st.note}>모집 정보가 아직 준비되지 않았어요. 참여 안내 글을 확인해 주세요.</Text></View>;
  if (!campaign.evaluation_expires_at) return <View style={{gap:10}}>{previousView}<Text style={st.note}>평가 영상 접수가 아직 준비되지 않았어요. 참여 안내 글을 확인해 주세요.</Text></View>;
  if (!list.length) return <View style={{gap:10}}>{previousView}<Text style={st.note}>낼 수 있는 새 기록이 없어요. 요리를 찍어 저장하면 여기에 보여요.</Text></View>;
  async function perform(id:string, work:(g:EvaluationGuard)=>Promise<void>) {
    if(sending.current!==null) return;
    const epoch=viewEpoch.current, operation=++sequence.current;
    sending.current=operation; setBusy(id);
    try { await runEvaluation(keyFor(id),10000,base=>work(scoped(base,epoch))); }
    catch(e) { if(mounted.current && viewEpoch.current===epoch) { setKnown(m=>({...m,[id]:false})); setResult(m=>({...m,[id]:safeError(e,"상태를 확인하지 못했어요. 다시 확인해 주세요.")})); } }
    finally { if(sending.current===operation) sending.current=null; if(mounted.current && viewEpoch.current===epoch)setBusy(null); }
  }
  async function saveUpload(r: Rec, uploaded: NonNullable<Rec["upload"]>, g: EvaluationGuard) {
    const id=r.id; check(g); g.limit(10000);
    setEvaluationUncertain(uploadKey(id),true);
    const saved=await updateRecordIf(id, current => JSON.stringify(current.upload ?? null)===JSON.stringify(r.upload ?? null), {upload:uploaded,evaluationCampaignId:campaignId});
    check(g); if(!saved) throw new Error("기기 저장을 확인하지 못했어요. 다시 눌러 확인해 주세요.");
    g.limit(10000); const stored=await Store.loadStrict(); check(g);
    if (!stored.records.some(x=>x.id===id && x.upload?.request_id===uploaded.request_id && x.upload?.campaign_id===campaignId && x.upload?.ownerId===uploaded.ownerId && x.upload?.state===uploaded.state))
      throw new Error("기기 저장을 확인하지 못했어요. 다시 눌러 확인해 주세요.");
    g.limit(10000); const owner=await evaluationOwner(()=>check(g)); check(g);
    if(owner!==uploaded.ownerId) throw new Error("원래 계정으로 로그인한 뒤 확인해 주세요.");
    g.limit(10000); await clearEvaluationPending(id,campaignId,()=>!g.active()); check(g);
    setEvaluationUncertain(uploadKey(id),false);
    setResult(m=>({...m,[id]:"영상을 올렸어요. 처리 후 신청해 주세요."}));
  }
  async function upload(r: Rec) { await perform(r.id,async g=>{
    const current=await evaluationOwner(()=>check(g)); check(g); setOwnerId(current);
    if(r.upload?.purpose === "evaluation" && r.upload.ownerId !== current) throw new Error("원래 계정으로 다시 확인해 주세요");
    g.limit(10000); const uri=await Store.videoUri(r.id);
    try {
      check(g); if (!uri) throw new Error("이 휴대폰에 영상이 없어요");
      g.limit(15*60*1000); const uploaded=await sendEvaluation(r,uri,campaignId,t=>{if(g.active()&&mounted.current)setResult(m=>({...m,[r.id]:t}));},15*60*1000,()=>!g.active() || !mounted.current);
      check(g); g.limit(10000); const raw=await verifyEvaluationPending(r.id,campaignId,()=>check(g)); check(g);
      const p=raw ? JSON.parse(raw) : null;
      if(!p || p.phase!=="requested" || p.requestId!==uploaded.request_id || p.ownerId!==current || p.recordId!==r.id || p.campaignId!==campaignId) throw new Error("전송 상태를 확인하지 못했어요. 다시 확인해 주세요.");
      await saveUpload(r,uploaded,g);
    } finally { if(uri?.startsWith("blob:") && typeof URL!=="undefined") URL.revokeObjectURL(uri); }
  }); }
  async function recover(r: Rec) { await perform(r.id,async g=>{
    const current=await evaluationOwner(()=>check(g)); check(g); setOwnerId(current);
    g.limit(10000); const raw=await verifyEvaluationPending(r.id,campaignId,()=>check(g)); check(g);
    if(!raw) {
      if(!r.upload || r.upload.ownerId!==current || r.upload.campaign_id!==campaignId) throw new Error("저장 상태를 확인하지 못했어요.");
      await saveUpload(r,r.upload,g); return;
    }
    const p=JSON.parse(raw);
    if(p.phase!=="requested" || !p.requestId || p.ownerId!==current || p.recordId!==r.id || p.campaignId!==campaignId) throw new Error("이전 전송 상태를 먼저 확인해 주세요.");
    const uploaded={request_id:p.requestId,state:p.state||"unknown",sent:new Date().toISOString(),purpose:"evaluation" as const,campaign_id:campaignId,ownerId:current};
    await saveUpload(r,uploaded,g);
  }); }
  async function refreshStatus(r: Rec) { if(!r.upload)return; await perform(r.id,async g=>{
    const current=await evaluationOwner(()=>check(g)); check(g); setOwnerId(current);
    if(r.upload?.ownerId!==current) throw new Error("원래 계정으로 다시 확인해 주세요");
    g.limit(120000); const state=await evaluationStatus(r.upload.request_id,current,()=>check(g)); check(g);
    g.limit(10000); setEvaluationUncertain(uploadKey(r.id),true);
    const saved=await updateRecordIf(r.id,x=>x.upload?.request_id===r.upload?.request_id && x.upload?.ownerId===current,{upload:{...r.upload,state}}); check(g);
    if(!saved) throw new Error("기기 저장을 확인하지 못했어요. 다시 확인해 주세요.");
    g.limit(10000); const stored=await Store.loadStrict(); check(g);
    if(!stored.records.some(x=>x.id===r.id && x.upload?.request_id===r.upload?.request_id && x.upload?.ownerId===current && x.upload?.state===state)) throw new Error("기기 저장을 확인하지 못했어요.");
    g.limit(10000); if(await evaluationOwner(()=>check(g))!==current) throw new Error("원래 계정으로 다시 확인해 주세요"); check(g);
    setEvaluationUncertain(uploadKey(r.id),false);
    setResult(m=>({...m,[r.id]:state === "succeeded" ? "처리가 끝났어요. 신청해 주세요." : ["failed","cancelled"].includes(state) ? "영상 처리가 끝나지 않았어요. 다시 보내려면 버튼을 눌러 주세요." : "아직 처리 중이에요. 나중에 다시 확인해 주세요."}));
  }); }
  async function retrySubmission(r: Rec) { await perform(r.id,async g=>{
    const current=await evaluationOwner(()=>check(g)); check(g);
    const marker=await readEvaluationSubmission(r.id,campaignId); check(g);
    if(!marker || marker.ownerId!==current || marker.protocol!=="v2" || marker.phase!=="started") throw new Error("원래 계정의 신청 상태를 확인해 주세요.");
    g.limit(20000);
    const x=await submitRewardV2(r.id,marker.campaignId,marker.actionId,current,true,{requestId:marker.requestId ?? "",stepRevision:marker.stepRevision ?? 0},{check:()=>check(g)}); check(g);
    if(x.submission_id!==marker.actionId || typeof x.state!=="string") throw new Error("신청 결과를 확인하지 못했어요.");
    if(await evaluationOwner(()=>check(g))!==current) throw new Error("원래 계정으로 다시 확인해 주세요"); check(g);
    g.limit(10000); await confirmEvaluationSubmission(marker,x.submission_id,x.state,()=>!g.active()); check(g);
    setMarkers(m=>({...m,[r.id]:{...marker,phase:"confirmed",submissionId:x.submission_id,state:x.state}}));
    setResult(m=>({...m,[r.id]:x.state==="screened_out" ? "리워드 대상이 아니에요. 내역을 확인해 주세요." : "신청 결과를 확인했어요."})); onDone();
  }); }
  async function apply(r: Rec, retryEdited = false) { await perform(r.id,async g=>{
    if(previousError || scanning) throw new Error("이전 신청 상태부터 다시 확인해 주세요.");
    const current=await evaluationOwner(()=>check(g)); check(g); setOwnerId(current);
    if(r.upload?.ownerId!==current) throw new Error("원래 계정으로 다시 확인해 주세요");
    g.limit(10000); const existing=await readEvaluationSubmission(r.id,campaignId); check(g);
    if(existing) {
      if(existing.ownerId!==current) throw new Error("원래 계정으로 다시 확인해 주세요");
      if(existing.phase!=="prepared" && !(retryEdited && existing.phase==="confirmed" && existing.state==="screened_out" && existing.inputFingerprint && existing.inputFingerprint!==fingerprint(r))) { setEvaluationUncertain(submitKey(r.id),true); throw new Error("이전 신청 결과를 내역에서 먼저 확인해 주세요."); }
      if(existing.phase==="prepared") { g.limit(10000); await clearEvaluationSubmission(existing); check(g); setEvaluationUncertain(submitKey(r.id),false); if(existing.prior) throw new Error("이전 결과를 복구했어요. 수정 후 새 신청을 다시 눌러 주세요."); }
    }
    if(!existing && screenedOut.has(r.id)) throw new Error("이전 신청의 수정 전 내용을 확인할 수 없어요. 내역을 확인해 주세요.");
    g.limit(120000); const revision=await syncEvaluationSteps(r,campaignId,()=>check(g)); check(g);
    g.limit(10000); const saved=await updateRecordIf(r.id,x=>x.upload?.request_id===r.upload?.request_id && x.upload?.ownerId===current && x.stepRev===r.stepRev && JSON.stringify(x.steps)===JSON.stringify(r.steps) && x.readId===r.readId && x.confirmMode===r.confirmMode,{stepRev:revision}); check(g);
    if(!saved) throw new Error("단계 저장을 확인하지 못했어요. 다시 확인해 주세요.");
    g.limit(10000); const stored=await Store.loadStrict(); check(g);
    if(!stored.records.some(x=>x.id===r.id && x.upload?.request_id===r.upload?.request_id && x.upload?.ownerId===current && x.stepRev===revision && JSON.stringify(x.steps)===JSON.stringify(r.steps) && x.readId===r.readId && x.confirmMode===r.confirmMode)) throw new Error("단계 저장을 확인하지 못했어요.");
    if(!completeQuality(await savedQuality(r))) throw new Error("AI 결과의 구간·라벨링 품질 평가를 먼저 저장해 주세요.");
    check(g); g.limit(20000);
    await flushRatings(id=>stored.records.find(x=>x.id===id)); check(g);
    const marker:EvaluationSubmissionMarker={ownerId:current,recordId:r.id,campaignId,actionId:Crypto.randomUUID(),phase:"prepared",protocol:"v2",requestId:r.upload?.request_id,stepRevision:revision,inputFingerprint:fingerprint(r),prior:existing?.phase==="confirmed" ? existing : undefined};
     g.limit(10000); await prepareEvaluationSubmission(marker,()=>!g.active() || !mounted.current,existing?.phase==="confirmed" ? existing : undefined); check(g);
    setEvaluationUncertain(submitKey(r.id),true); setMarkers(m=>({...m,[r.id]:marker}));
    g.limit(20000);
    const x:RewardSubmitted=await submitRewardV2(r.id,campaignId,marker.actionId,current,false,{requestId:marker.requestId ?? "",stepRevision:marker.stepRevision ?? 0},{
      beforeSubmit: async expired=>{ await startEvaluationSubmission(marker,()=>expired() || !g.active() || !mounted.current); check(g); },
      check:()=>check(g),
      onStarted:()=>{if(g.active())setMarkers(m=>({...m,[r.id]:{...marker,phase:"started"}}));},
      onUnsent:async()=>{await clearEvaluationSubmission(marker);},
    });
    check(g); g.limit(10000); if(await evaluationOwner(()=>check(g))!==current) throw new Error("원래 계정으로 다시 확인해 주세요"); check(g);
    if(x.submission_id!==marker.actionId || typeof x.state!=="string") throw new Error("신청 결과를 확인하지 못했어요. 내역을 확인해 주세요.");
    g.limit(10000); await confirmEvaluationSubmission(marker,x.submission_id,x.state,()=>!g.active()); check(g);
    setMarkers(m=>({...m,[r.id]:{...marker,phase:"confirmed",submissionId:x.submission_id,state:x.state}}));
    const msg=x.state === "screened_out" ? `받을 수 없어요: ${failedGates(x, campaign?.min_duration_s).join(", ") || "조건이 맞지 않아요"}` : "심사를 시작했어요. 결과는 내역에서 볼 수 있어요";
    setResult(m=>({...m,[r.id]:msg})); toast(x.state === "screened_out" ? "리워드 대상이 아니에요" : "리워드를 신청했어요"); onDone();
  }); }
  return (
    <View style={{ gap: 10 }}>
      {previousView}
      {/* 2026-11-10 (진미리): said as "when it passes review, while the budget lasts", not as a promise per video */}
      {/* S15P31E109-839: a points-per-hour campaign says its rate in p (no 원); the won campaign keeps its text */}
      {isTimeCampaign(campaign) ? <TimeApplyIntro perHour={Number(campaign.points_per_hour) || DEFAULT_POINTS_PER_HOUR} dailyCap={campaign.daily_cap} monthlyCap={campaign.monthly_cap} holdDays={campaign.hold_days} /> :
      <Text style={st.note}>
        심사를 통과한 영상은 한 편에 {won(campaign.base_points)}을 드려요.{"\n"}
        하루 {campaign.daily_cap}편, 한 달 {campaign.monthly_cap}편까지 낼 수 있어요.{"\n"}
        승인 뒤 {campaign.hold_days}일이 지나면 받을 수 있어요.{"\n"}
        이번 리워드 예산이 다 쓰이면 일찍 끝날 수 있어요.
      </Text>}
      {list.map((r) => {
        // what is still missing is said right away; the button only shows once the app sees nothing missing
        const foreign = r.upload?.purpose === "evaluation" && (!ownerId || r.upload.ownerId !== ownerId);
        const evaluationReady = !foreign && r.upload?.purpose === "evaluation" && r.upload.campaign_id === campaignId;
        const checks = applyChecks(evaluationReady ? r : { ...r, upload: undefined }, campaign), missing = checks.filter((g) => !g.ok), done = result[r.id];
        const failed = evaluationReady && ["failed","cancelled"].includes(r.upload?.state || "");
        const uncertainUpload = evaluationUncertain(uploadKey(r.id));
        const uncertainSubmit = evaluationUncertain(submitKey(r.id));
        const active = evaluationRunning(keyFor(r.id));
        const ready = !previousError && !scanning && !!known[r.id] && !(screenedOut.has(r.id) && !markers[r.id]) && evaluationReady && r.upload?.state === "succeeded" && !uncertainUpload && !uncertainSubmit && missing.length === 0;
        return (
          <View key={r.id} style={st.item} accessibilityLabel={`${r.dish}, ${ready ? "신청할 수 있어요" : "조건 확인 필요"}`}>
            <View style={{ gap: 2 }}>
              <Text style={st.dish} numberOfLines={2}>{r.dish}</Text>
              <Text style={st.sub}>{dayLabel(r.date)} · {r.steps.length}단계 · {ready ? "낼 수 있어요" : "아직 낼 수 없어요"}</Text>
            </View>
            {isTimeCampaign(campaign) ? <TimeApplyEstimate seconds={r.duration} perHour={Number(campaign.points_per_hour) || DEFAULT_POINTS_PER_HOUR} /> : null}
            {!foreign && missing.map((g) => (
              <View key={g.id} style={[s.row, { alignItems: "flex-start", gap: 8 }]}>
                <Icon name="alert-circle" size={20} color={C.brandInk} />
                <Text style={[st.check, { color: C.brandInk, fontWeight: "600" }]}>{g.fix}</Text>
              </View>
            ))}
            {foreign ? <Text style={st.check}>원래 계정으로 로그인한 뒤 확인해 주세요.</Text> : null}
            {known[r.id] && screenedOut.has(r.id) && !markers[r.id] ? <Text style={st.check}>이전 신청의 수정 전 내용을 이 기기에서 확인할 수 없어요. 내역을 확인해 주세요.</Text> : null}
            {done && !foreign ? <Text style={[st.check, { fontWeight: "700", color: C.ink }]}>{done}</Text> : null}
            {!known[r.id] ? <Button title={active ? "저장 상태 확인 중…" : "저장 상태 다시 확인"} disabled={active || busy !== null} onPress={() => inspect(r)} /> : null}
            {known[r.id] && uncertainSubmit ? <><Text style={st.check}>{markers[r.id]?.phase === "prepared" ? "신청 준비만 저장됐어요. 다시 확인할 수 있어요." : markers[r.id]?.phase === "confirmed" ? "신청 결과를 확인했어요. 내역에서 확인해 주세요." : "신청 결과가 불확실해요. 내역을 확인한 뒤 운영자에게 문의해 주세요."}</Text>{markers[r.id]?.phase === "prepared" ? <Button title="신청 준비 다시 확인" disabled={active || busy !== null} onPress={() => apply(r)} /> : <Button title="신청 내역 다시 확인" disabled={active || busy !== null} onPress={onDone} />}{markers[r.id]?.phase === "started" && markers[r.id]?.protocol === "v2" ? <><Text style={st.check}>신청 당시의 영상과 단계로 같은 신청을 다시 보내요. 이전 요청이 접수되지 않았다면 이번에 신청될 수 있어요.</Text><Button title="같은 신청 다시 보내기" disabled={active || busy !== null} onPress={() => retrySubmission(r)} /></> : null}{markers[r.id]?.phase === "confirmed" && markers[r.id]?.state === "screened_out" && markers[r.id]?.inputFingerprint && markers[r.id]?.inputFingerprint !== fingerprint(r) ? <Button title="수정 후 새 신청" disabled={active || busy !== null} onPress={() => apply(r,true)} /> : null}</> : null}
            {known[r.id] && !foreign && markers[r.id]?.phase === "confirmed" && markers[r.id]?.state === "screened_out" && !uncertainUpload ? <Button title="수정 영상 다시 보내기" disabled={busy !== null || active} onPress={() => upload(r)} /> : null}
            {known[r.id] && !foreign && !uncertainSubmit && (!evaluationReady || failed || uncertainUpload) ? <Button title={busy === r.id ? "영상을 보내는 중…" : uncertainUpload ? "저장 다시 확인" : failed ? "영상 다시 보내기" : "평가 영상 올리기"} icon="cloud-upload-outline" disabled={busy !== null || active} onPress={() => uncertainUpload ? recover(r) : upload(r)} /> : null}
            {known[r.id] && !uncertainUpload && !uncertainSubmit && evaluationReady && !failed && r.upload?.state !== "succeeded" ? <Button title={busy === r.id ? "확인하는 중…" : "처리 상태 확인"} disabled={busy !== null || active} onPress={() => refreshStatus(r)} /> : null}
            {!ready ? null : <Button title={busy === r.id ? "신청하는 중…" : "리워드 신청"} icon="cash-outline" disabled={busy !== null || active} onPress={() => apply(r)} />}
          </View>
        );
      })}
    </View>
  );
}

function safeError(e: unknown, fallback: string): string {
  if ((e as {code?:string})?.code === "input_changed") return "신청할 영상이나 단계가 바뀌었어요. 기록과 신청 내역을 확인해 주세요.";
  if ((e as {code?:string})?.code === "submission_conflict") return "이미 진행 중인 신청이 있어요. 신청 내역을 확인해 주세요.";
  if ((e as {code?:string})?.code === "no_open_campaign") return "이전 신청을 찾지 못했고 모집 기간이 끝났어요. 내역을 확인해 주세요.";
  const message=(e as Error)?.message;
  return typeof message === "string" && /^[가-힣0-9 .,!?…·]+$/.test(message) ? message : fallback;
}

const st = StyleSheet.create({
  note: { fontSize: 16, lineHeight: 23, color: C.ink2 },
  item: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 16, padding: 14, gap: 10 },
  dish: { fontSize: 18, lineHeight: 24, fontWeight: "700", color: C.ink },
  sub: { fontSize: 15, color: C.ink2 },
  check: { flex: 1, fontSize: 16, lineHeight: 22, color: C.ink2 },
});
