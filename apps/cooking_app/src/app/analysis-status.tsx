import Constants from "expo-constants";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Platform, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { StageArt } from "../components/StageArt";
import { StageRing } from "../components/StageRing";
import { aheadText, clockText, serverNotice, type ServerWait } from "../lib/bgnotice";
import { analysisWait } from "../lib/appsvc";
import { BackBar, Button } from "../components/ui";
import { backToTab } from "../lib/nav";
import { elapsedText, phaseRow, PIPE_NOTES } from "../lib/splitJob";
import { useBackHandler } from "../lib/useBackHandler";
import { analysisPointers, recipeStepsCaps, requestApi } from "../lib/analysisTransport";
import { pointersFor, reconcilePointer, stepDraft, viewStatus, type AnalysisPointer, type RequestStatus } from "../lib/durableAnalysis";
import { registerAnalysisNotifications, type NoticeRegistration } from "../lib/analysisNotifications";
import { WebPushCard } from "../components/WebPushCard";
import { shouldAutoOpenSteps } from "../lib/analysisNotificationRoute";
import { stoppedLines } from "../lib/analysisview";
import { closeCard, reopenCard } from "../lib/cardclosecore";
import { accessToken } from "../lib/auth";
import { tokenSubject } from "../lib/ratingcore";
import { s } from "../lib/theme";
import { useApp } from "../lib/state";
import { savedToMine, statusReady } from "../lib/reviewsave";
import * as Store from "../lib/store";
import { localDay } from "../lib/domain";
import { firstSteps } from "../lib/readtrail";
import { stampFollowed } from "../lib/followrec";
import { followedOfRecord } from "../lib/followstore";

const noticeText: Record<NoticeRegistration,string> = {
  registered: "알림을 신청했어요. 앱을 열면 언제든 현재 상태를 다시 확인할 수 있어요.",
  permission_denied: "알림 권한이 꺼져 있어요. 이 화면에서 분석 상태를 확인할 수 있어요.",
  unsupported: "이 환경에서는 기기 알림을 쓸 수 없어요. 이 화면에서 상태를 확인해 주세요.",
  project_unconfigured: "이 앱 빌드에는 원격 알림 설정이 없어요. 이 화면에서 상태를 확인해 주세요.",
  server_unconfigured: "서버 알림 발송이 아직 설정되지 않았어요. 이 화면에서 상태를 확인해 주세요.",
  server_unavailable: "알림을 등록하지 못했어요. 이 화면에서 상태를 확인해 주세요.",
};

/** S15P31E109-906 (team QA 11/17): there is no 상태 새로고침 button any more; while this screen is open, the app is in front and the analysis is not over,
 *  the status is asked for again by itself this often (and at once when the app comes back to the front) */
const POLL_MS = 5000;
const LONG_NOTICE_S = 20 * 60; // S15P31E109-938: 20분 넘는 영상만 늦어질 수 있다고 알린다

/** remote notices need the push project in this build (and a phone); without it the button is not shown (S15P31E109-792) */
const pushReady = Platform.OS !== "web" && !!Constants.easConfig?.projectId;

export default function AnalysisStatusScreen() {
  const router=useRouter();
  const { requestId, recordId, open }=useLocalSearchParams<{requestId?:string;recordId?:string;open?:string}>();
  const autoOpened=useRef(false);   // S15P31E109-954: a notice's "열기" opens the step check once, not again when the person comes back here
  const [pointer,setPointer]=useState<AnalysisPointer|null>(null);
  const [status,setStatus]=useState<RequestStatus|null>(null);
  const [wait,setWait]=useState<ServerWait|null>(null);
  const [message,setMessage]=useState("");
  const [busy,setBusy]=useState(false);
  const { setDraft, data, ready: recordsLoaded }=useApp();
  // S15P31E109-882: the step review needs the video kept on this phone; when it is not here the result is not offered, and the screen says why up front
  const [hasVideo,setHasVideo]=useState<boolean|null>(null);
  const refreshNumber=useRef(0);
  const settled=useRef(false);   // the analysis is over (steps ready, failed, cancelled): nothing more to ask for until a retry
  const refresh=useCallback(async()=>{
    const current=++refreshNumber.current;
    const owner=tokenSubject(await accessToken());
    if(!owner||(!requestId&&!recordId)){if(current===refreshNumber.current){setPointer(null);setStatus(null);setMessage("원래 계정으로 로그인하면 분석 상태를 다시 확인할 수 있어요.");}return;}
    const found=(await pointersFor(analysisPointers,owner)).find(p=>requestId?p.requestId===requestId:p.recordId===recordId);
    if(!found){if(current===refreshNumber.current){setPointer(null);setStatus(null);setMessage("이 계정의 분석 작업을 찾지 못했어요.");}return;}
    if(current!==refreshNumber.current||tokenSubject(await accessToken())!==owner)return;
    setPointer(found);
    if(!found.requestId&&!found.inputRef){setStatus(null);setMessage("영상 업로드 완료를 확인하지 못했어요. 원래 영상 화면에서 전송 상태를 확인해 주세요.");return;}
    try {
      const next=await reconcilePointer(analysisPointers,requestApi(owner),found,owner);
      if(current!==refreshNumber.current||tokenSubject(await accessToken())!==owner)return;
      if(!next){setMessage("분석 요청을 확인할 수 없어요. 영상 전송 상태를 다시 확인해 주세요.");return;}
      setPointer({...found,requestId:next.request_id});setStatus(next);setMessage("");
      // S15P31E109-938: the videos ahead and the recent reading times, counted on the app server, while it waits or is read
      if(next.state==="queued"||next.state==="running"){const w=await analysisWait(found.recordId);if(current===refreshNumber.current)setWait(w);}
      else setWait(null);
    } catch { if(current===refreshNumber.current&&tokenSubject(await accessToken())===owner)setMessage("서버에 연결하지 못했어요. 연결되면 같은 요청으로 상태를 자동으로 다시 확인해요."); }
  },[requestId,recordId]);
  useEffect(()=>{
    void refresh();
    let timer:ReturnType<typeof setInterval>|null=null;
    const start=()=>{ if(!timer) timer=setInterval(()=>{ if(!settled.current) void refresh(); },POLL_MS); };
    const stop=()=>{ if(timer){clearInterval(timer);timer=null;} };
    if(AppState.currentState==="active") start();
    const sub=AppState.addEventListener("change",state=>{if(state==="active"){void refresh();start();}else stop();});
    return()=>{refreshNumber.current++;stop();sub.remove();};
  },[refresh]);
  const keptId=pointer?.recordId;
  useEffect(()=>{
    if(!keptId){setHasVideo(null);return;}
    let live=true;
    Store.hasVideo(keptId).then(v=>{if(live)setHasVideo(v);},()=>{if(live)setHasVideo(null);});
    return()=>{live=false;};
  },[keptId]);
  // S15P31E109-906: a failed analysis says why; for "too long" it needs the longest video the server has verified, asked once for a failed request
  const failedId=status?.state==="failed"?status.request_id:null;
  const [maxS,setMaxS]=useState<number|null>(null);
  useEffect(()=>{
    if(!failedId)return;
    let live=true;
    void (async()=>{
      const owner=tokenSubject(await accessToken());
      const caps=owner?await recipeStepsCaps(owner):null;
      if(live&&caps)setMaxS(caps.maxS);
    })().catch(()=>{});
    return()=>{live=false;};
  },[failedId]);
  const view=viewStatus(status,!!pointer?.inputRef,{durationS:pointer?.durationSeconds,maxS});
  settled.current=view.phase==="ready"||view.phase==="failed"||view.phase==="cancelled";
  const moving=view.phase==="uploading"||view.phase==="queued"||view.phase==="analysing"||view.phase==="publishing";
  const [,setNow]=useState(0);
  useEffect(()=>{ if(!moving)return; const t=setInterval(()=>setNow(Date.now()),1000); return()=>clearInterval(t); },[moving]);
  // S15P31E109-792: reached from the analyze screen, a notice or the home card; its back used to walk back through them to the camera
  // ("요리를 찍으려면 카메라가 필요해요"). Back now goes home, where the card brings the person here again.
  const toHome=()=>backToTab(router,"/");
  useBackHandler(()=>{toHome();return true;});
  const rowNow=phaseRow(view.phase);
  // S15P31E109-895: an analysis that stopped (failed, not a cooking video, cancelled) has no stage row (phaseRow is -1), and the ring used to clamp that to the first
  // one and show "1/4 원본 영상 올리기" turning for it. It now shows a still alert sign and what happened, with no ring and no stage line.
  const stopped=rowNow<0;
  const stoppedText=stoppedLines(view.stage);
  const analysing=useRef<{t0:number|null;p0:number}>({t0:null,p0:0});
  const serverEta=status?.progress?.eta_s;
  // S15P31E109-964: is this record in 내 요리 already? (null: the records are still being read). Once it is, this screen says so and its button opens the saved card:
  // it used to offer 요리 단계 결과 확인 again, which made a new draft from the AI's first steps ("0/6 확인") for a record whose steps were checked and saved
  const saved:boolean|null=recordsLoaded&&pointer?savedToMine(data.records,pointer.recordId):null;
  const readyView=statusReady(saved===true);
  async function retry(){
    const owner=tokenSubject(await accessToken());if(!owner||!pointer?.requestId||!status?.revision)return;
    setBusy(true);
    try { await requestApi(owner).retry(pointer.requestId,`analysis-retry:${pointer.requestId}:${status.revision}`);await reopenCard(AsyncStorage,owner,pointer.recordId).catch(()=>{});await refresh(); }
    catch {setMessage("재시도 요청을 확인하지 못했어요. 잠시 뒤 상태를 다시 확인해 주세요.");}
    finally {setBusy(false);}
  }
  async function openResult(){
    if(busy||!pointer||!status||status.state!=="succeeded"||saved===null)return;
    // S15P31E109-964: a record that is in 내 요리 opens as its saved card, never as a new draft of the AI's first steps (that showed it as unchecked, and saving it
    // again would have replaced the steps the person checked). Its card on home goes away like it does when the steps are opened.
    if(saved){
      router.push({pathname:"/card",params:{id:pointer.recordId}});
      void closeCard(AsyncStorage,pointer.owner,pointer.recordId).catch(()=>{});
      return;
    }
    const owner=tokenSubject(await accessToken());
    if(owner!==pointer.owner){setMessage("원래 계정으로 다시 로그인해 주세요.");return;}
    const result=stepDraft(status.result?.analysis,pointer,status.request_id);
    if(!result){setMessage("저장된 요리 단계 결과를 검증하지 못했어요. 상태를 다시 확인해 주세요.");return;}
    setBusy(true);
    try{
      const uri=await Store.videoUri(pointer.recordId);
      if(!uri){setMessage("이 기기에 원본 영상이 없어요. 영상을 보관한 기기에서 결과를 열어 주세요.");return;}
      const from=await followedOfRecord(pointer.recordId); // S15P31E109-891: the card a 따라 찍기 recording followed, kept on this phone since its split started
      if(tokenSubject(await accessToken())!==owner){setMessage("계정이 바뀌었어요. 원래 계정으로 다시 확인해 주세요.");return;}
      const steps=result.steps;
      setDraft(stampFollowed({id:pointer.recordId,dish:pointer.dish||"오늘의 요리",date:pointer.recordedOn||localDay(),duration:pointer.durationSeconds,steps,train:false,mark:false,mime:pointer.mime||"video/mp4",bytes:pointer.bytes,origin:"read",made:pointer.createdAt,readId:result.readId,readOwnerSubject:owner,readModel:result.analyzer.replace(/^read:/,""),postVer:"server-original-v1",stepRev:1,firstSteps:firstSteps(steps)},from),uri);
      router.push("/result");
      void closeCard(AsyncStorage,owner,pointer.recordId).catch(()=>{});   // S15P31E109-895: the result was opened, so its card on home goes away for good
    }catch{setMessage("결과를 열지 못했어요. 다시 시도해 주세요.");}
    finally{setBusy(false);}
  }
  // S15P31E109-954: from a "끝났어요" notice (open=steps) the person lands on the step check, not on a screen with one more button to press
  useEffect(()=>{
    if(!shouldAutoOpenSteps({open,phase:view.phase,hasVideo,busy,already:autoOpened.current,saved}))return;
    autoOpened.current=true;
    void openResult();
  });   // eslint-disable-line react-hooks/exhaustive-deps
  const since=pointer?Date.now()-Date.parse(pointer.createdAt):0;
  // S15P31E109-796 (시안 C): the same finish time as the status-bar notice (bgnotice.serverNotice), shown under the ring
  if(view.phase==="analysing"&&analysing.current.t0===null) analysing.current={t0:Date.now(),p0:view.percent??0};
  const eta=pointer&&moving&&view.phase!=="uploading"?serverNotice({dish:pointer.dish??"",lengthS:pointer.durationSeconds,recordId:pointer.recordId,phase:view.phase,percent:view.percent,
    etaS:serverEta??null,now:Date.now(),startedAt:Date.parse(pointer.createdAt),reduceMotion:false,analysingT0:analysing.current.t0,analysingP0:analysing.current.p0,wait})?.title??"":"";
  // S15P31E109-938: while it waits, how many videos are before it (the ring's line says only "서버 대기")
  const ahead=view.phase==="queued"&&wait?.state==="waiting"?aheadText(wait):"";
  const sentence=view.phase==="ready"?readyView.title:rowNow>=0&&rowNow<PIPE_NOTES.length?PIPE_NOTES[rowNow].split(/[.,]/)[0]:view.stage;
  return <SafeAreaView style={s.screen}>{/* S15P31E109-883: the bar sits in the same 20 px page as the rest, not against the left edge of the phone */}<View style={[s.page,{paddingBottom:0,gap:0}]}><BackBar title="영상 분석 상태" onBack={toHome} /></View><ScrollView contentContainerStyle={[s.page,{gap:16}]}>
    {pointer?<View style={{alignItems:"center",gap:10}}>
      {pointer.dish?<Text style={s.small}>{pointer.dish}</Text>:null}
      {/* S15P31E109-796 (시안 C): one big ring with this stage's percent; it turns without a number while the server has none */}
      {stopped?<StageArt kind="warn" />:<StageRing row={rowNow} percent={view.percent} done={view.phase==="ready"} />}
      <Text style={[s.title,{textAlign:"center"}]}>{stopped?stoppedText.title:sentence}</Text>
      {stopped&&stoppedText.body?<Text style={[s.body,{textAlign:"center"}]}>{stoppedText.body}</Text>:null}
      {ahead?<Text style={[s.body,{textAlign:"center",fontWeight:"700"}]}>{ahead}</Text>:null}
      {eta?<Text style={[s.body,{textAlign:"center"}]}>{eta}</Text>:view.phase==="ready"?<Text style={[s.body,{textAlign:"center"}]}>{`${pointer.dish||"오늘의 요리"} · ${clockText(Date.now())} 확인`}</Text>:null}
      {moving?<Text style={s.small}>{`시작한 지 ${elapsedText(since)}`}</Text>:null}
      {/* S15P31E109-938 (QA s7r): 20분까지 받기로 했고 20분 영상도 잘 처리된다. 20분이 넘을 때만 늦어질 수 있다고 알린다 */}
      {moving&&pointer.durationSeconds>LONG_NOTICE_S?<Text style={[s.small,{textAlign:"center"}]}>20분이 넘는 영상은 끝나는 시각이 더 늦어질 수 있어요.</Text>:null}
    </View>:<><Text style={s.title}>영상 분석 상태</Text><Text style={s.body}>{message}</Text></>}
    {pointer?<>
      {message?<Text style={s.small}>{message}</Text>:null}
      {view.phase==="ready"&&readyView.opens==="steps"&&hasVideo===false?<Text style={s.body}>이 휴대폰에는 영상이 없어서 단계를 확인할 수 없어요. 영상을 보관한 휴대폰에서 열어 주세요.</Text>:null}
      {view.phase==="ready"?<Button title={readyView.button} icon={readyView.opens==="steps"?"checkmark-circle":undefined} disabled={busy||saved===null||(readyView.opens==="steps"&&hasVideo===false)} onPress={()=>{void openResult();}} />:null}
      {view.retryable?<Button title="분석 다시 시도" disabled={busy} onPress={()=>{void retry();}} />:null}
      <Button kind={view.phase==="ready"?"ghost":"primary"} title="홈으로 가기" icon="home-outline" onPress={toHome} />
      {/* -792: a build without the push project (EAS projectId) cannot get remote notices; the button only said so after a press */}
      {pushReady&&moving?<Button kind="ghost" title="완료 알림 켜기" onPress={()=>{void registerAnalysisNotifications().then(result=>setMessage(noticeText[result]));}} />:null}
      {/* S15P31E109-941: the web app's own way (Home Screen app + Web Push) */}
      {Platform.OS==="web"&&moving&&view.phase!=="uploading"?<WebPushCard when="after" />:null}
      <Text style={s.small}>{view.phase==="uploading"?"영상을 올리는 동안에는 앱을 열어 두세요. 다 올라간 뒤에는 앱을 닫아도 서버가 분석을 이어 가요.":moving?"서버가 분석을 이어 가요. 앱을 닫아도 되고, 홈 화면 위쪽 카드에서 언제든 다시 볼 수 있어요.":""}</Text>
    </>:<Button title="다시 확인" onPress={()=>{void refresh();}} />}
  </ScrollView></SafeAreaView>;
}
