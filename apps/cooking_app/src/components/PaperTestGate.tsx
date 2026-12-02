import { useEffect, useRef, useState, type ReactNode } from "react";
import { ActivityIndicator, AppState, Platform, Text, View } from "react-native";
import { Button } from "./ui";
import { C, s } from "../lib/theme";
import { svcConfig } from "../lib/appsvc";
import { getPaperPolicy, PAPER_TEST_CAMPAIGN, PAPER_TEST_MODE } from "../lib/paperTestPolicy";

// 일반 빌드는 요청 없이 기존 화면을 그대로 쓴다. 테스트 빌드는 서버 정책이 확인될 때만 열린다.
export function PaperTestGate({children}:{children:ReactNode}) {
  const [state,setState]=useState<"loading"|"ready"|"error">(PAPER_TEST_MODE ? "loading" : "ready");
  const generation=useRef(0);
  const [everReady,setEverReady]=useState(!PAPER_TEST_MODE), [endsAt,setEndsAt]=useState(0);
  async function check() {
    const id=++generation.current; setState("loading");
    try {
      let timer:ReturnType<typeof setTimeout> | undefined;
      const cfg=await Promise.race([svcConfig(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(new Error("timeout")),10000);})]).finally(()=>{if(timer)clearTimeout(timer)});
      if(generation.current!==id)return;
      const base=cfg.base ? cfg.base.replace(/\/+$/, "") : Platform.OS==="web" ? `${location.origin}/api/app/v1` : "https://k15e109.p.ssafy.io/api/app/v1";
      const policy=await getPaperPolicy(base,PAPER_TEST_CAMPAIGN);
      if(generation.current===id){setEndsAt(Date.parse(policy.ends_at));setEverReady(true);setState("ready");}
    } catch { if(generation.current===id)setState("error"); }
  }
  useEffect(()=>{if(PAPER_TEST_MODE)void check();return ()=>{generation.current++};},[]);
  useEffect(()=>{
    if(!PAPER_TEST_MODE || state!=="ready")return;
    const timer=setTimeout(()=>void check(),Math.max(1,Math.min(60000,endsAt-Date.now())));
    const sub=AppState.addEventListener("change", next=>{if(next==="active")void check();});
    return ()=>{clearTimeout(timer);sub.remove();};
  },[state,endsAt]);
  if(!PAPER_TEST_MODE) return <>{children}</>;
  return <View style={{flex:1}}>
    {everReady ? <View style={state==="ready" ? {flex:1} : {display:"none"}} pointerEvents={state==="ready" ? "auto" : "none"} accessibilityElementsHidden={state!=="ready"} importantForAccessibility={state==="ready" ? "auto" : "no-hide-descendants"} aria-hidden={state!=="ready"}>{children}</View> : null}
    {state!=="ready" ? <View style={[s.screen,{position:"absolute",top:0,bottom:0,left:0,right:0,justifyContent:"center",padding:24,gap:16}]}>
    <Text style={s.h2}>테스트 모집 안내 확인</Text>
    <Text style={s.body}>{state==="loading" ? "모집 정책을 확인하고 있어요." : "테스트 모집 정책을 확인하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요."}</Text>
    {state==="loading" ? <ActivityIndicator color={C.brand}/> : <Button title="다시 확인" onPress={check}/>}
    </View> : null}
  </View>;
}
