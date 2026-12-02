import { Stack, useRootNavigationState, useRouter } from "expo-router";
import { useEffect } from "react";
import { useFonts } from "expo-font";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AppStateProvider } from "../lib/state";
import { C } from "../lib/theme";
import { reportError } from "../lib/appsvc";
import { ToastHost } from "../components/ui";
import { capFontScale } from "../lib/fontcap";
import { PaperTestGate } from "../components/PaperTestGate";
import { KeyboardRoot } from "../components/KeyboardSafe";
import { AppState as RNAppState, Platform, View } from "react-native";
import { accessToken } from "../lib/auth";
import { tokenSubject } from "../lib/ratingcore";
import { analysisPointers } from "../lib/analysisTransport";
import { pointersFor } from "../lib/durableAnalysis";
import { noticeOpensSteps, requestFromNotice } from "../lib/analysisNotificationRoute";
import { isRewardNotice } from "../lib/participationrewards";
import { registerAnalysisNotifications } from "../lib/analysisNotifications";
import { startKeepAlive } from "../lib/bgSplit";
import { stopDailyReminder } from "../lib/remind";
import { DeviceGuide } from "../components/DeviceGuide";
import { noticeKey, recentKeys } from "../lib/backplan";
import { preloadSound } from "../lib/usesound";

// 5060 D4-B: the phone's larger-text setting applies up to 1.3x (before any screen draws)
capFontScale();

// S15P31E109-795: the original-video upload and the analysis wait go on with the app in the background (Android: status bar progress)
startKeepAlive();
stopDailyReminder();   // S15P31E109-922

// -556 QA: the web page said lang="en", so screen readers read the Korean screens with an English voice
if (typeof document !== "undefined") document.documentElement.lang = "ko";

// S15P31E109-888 (QA 11/16: "갑자기 다른 화면으로 이동"): one notification tap reaches the app twice (the listener, and the "last response" asked at
// start); it is decided by lib/backplan.ts (recentKeys) that it opens one screen, not two.
const firstDelivery = recentKeys();   // one notification tap, however many times it is delivered

// S15P31E109-891: the app no longer opens 결과 확인 by itself when it starts. -511 pushed it 0.3 s after the navigator came up whenever the app had been
// closed while steps were being fixed, and -888 made that once per run and only over home; but a screen that opens with nobody pressing anything is what
// the QA 11/16 report was about. The steps stay kept on the phone, and home's "단계 이어서 확인하기" card (app/(tabs)/index.tsx) opens them when the person asks.

// A notification is only a request to recheck. The server and current account decide what
// may be shown; the push body never supplies a recipe or opens the result screen by itself.
function ReopenAnalysisNotice() {
  const router=useRouter();
  const nav=useRootNavigationState();
  useEffect(()=>{
    if(Platform.OS==="web"||!nav?.key)return;
    let live=true;
    let n:typeof import("expo-notifications");
    try { n=require("expo-notifications"); } catch { return; }
    const open=async(response:import("expo-notifications").NotificationResponse)=>{
      // S15P31E109-888: the tap that started the app reaches here twice (the listener and the "last response" asked below): one screen, not two
      if(!firstDelivery(noticeKey(response)))return;
      // S15P31E109-932: 지급 알림("10,000원이 들어왔어요")은 포인트 화면으로. 무엇을 보일지는 그 화면이 서버에 다시 묻는다
      if(isRewardNotice(response.notification.request.content.data)){
        if(!live)return;
        router.push("/points");
        await n.clearLastNotificationResponseAsync().catch(()=>{});
        return;
      }
      const owner=tokenSubject(await accessToken());if(!owner||!live)return;
      const pointers=await pointersFor(analysisPointers,owner);
      const requestId=requestFromNotice(response.notification.request.content.data,owner,pointers);
      if(!requestId||!live||tokenSubject(await accessToken())!==owner)return;
      // S15P31E109-954: "끝났어요" goes on to the step check; "멈췄어요" stays on the status screen with its reason and 다시 시도
      router.push({pathname:"/analysis-status",params:noticeOpensSteps(response.notification.request.content.data)?{requestId,open:"steps"}:{requestId}});
      await n.clearLastNotificationResponseAsync().catch(()=>{});
    };
    const sub=n.addNotificationResponseReceivedListener(response=>{void open(response);});
    void n.getLastNotificationResponseAsync().then(response=>{if(response)void open(response);}).catch(()=>{});
    return()=>{live=false;sub.remove();};
  },[nav?.key]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

// S15P31E109-792: an open server analysis used to push its status screen on every app start (finished ones too), and that screen's back then
// walked through to the camera. It is now a card at the top of home (components/AnalysisCards.tsx), so the app opens where the person expects.

function KeepAnalysisNoticeOwner() {
  useEffect(()=>{
    // S15P31E109-941: the web app keeps its Web Push subscription fresh too (registerWeb never asks; it only re-sends an allowed one)
    const sync=()=>{void registerAnalysisNotifications(false);}; // never asks permission on startup
    sync();
    const sub=RNAppState.addEventListener("change",state=>{if(state==="active")sync();});
    return()=>sub.remove();
  },[]);
  return null;
}

// S15P31E109-910: the kept sound choices of the video screens are read once the first screen is up, so that a video screen does not ask the phone's storage
// while it is opening (lib/usesound.ts preloadSound)
function PreloadSound() {
  useEffect(() => {
    const t = setTimeout(() => { void preloadSound(); }, 2000);
    return () => clearTimeout(t);
  }, []);
  return null;
}

// 오류 보고 (S15P31E109-328): uncaught errors go to the team log once each (message only, no data); the app's own handling stays
const g = globalThis as { ErrorUtils?: { getGlobalHandler: () => (e: unknown, fatal?: boolean) => void; setGlobalHandler: (h: (e: unknown, fatal?: boolean) => void) => void } };
if (g.ErrorUtils) {
  const prev = g.ErrorUtils.getGlobalHandler();
  g.ErrorUtils.setGlobalHandler((e, fatal) => { reportError(fatal ? "crash" : "error", String((e as Error)?.message ?? e)); prev(e, fatal); });
} else if (typeof window !== "undefined" && window.addEventListener) {
  window.addEventListener("error", (ev) => reportError("web.error", String(ev.message)));
  window.addEventListener("unhandledrejection", (ev) => reportError("web.promise", String((ev.reason as Error)?.message ?? ev.reason)));
}

export default function RootLayout() {
  // 로딩 실패를 기다리지 않고 화면을 계속 표시한다.
  useFonts({
    Pretendard: require("../../assets/fonts/Pretendard-Regular.ttf"),
    PretendardBold: require("../../assets/fonts/Pretendard-Bold.ttf"),
  });
  const stack = (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: C.bg } }}>
      <Stack.Screen name="capture" options={{ presentation: "fullScreenModal" }} />
      <Stack.Screen name="cook/[key]" options={{ presentation: "fullScreenModal" }} />
    </Stack>
  );
  return (
    <SafeAreaProvider>
      {/* S15P31E109-893: the keyboard provider, so forms and sheets follow the keyboard frame by frame (components/KeyboardSafe.tsx) */}
      <KeyboardRoot>
      <PaperTestGate><AppStateProvider>
        <StatusBar style="dark" />
        {/* S15P31E109-863: on the web a closable device notice sits above the screens; the installed app keeps the bare stack */}
        {Platform.OS === "web" ? <View style={{ flex: 1 }}><DeviceGuide /><View style={{ flex: 1 }}>{stack}</View></View> : stack}
        <ToastHost />
        <ReopenAnalysisNotice />
        <KeepAnalysisNoticeOwner />
        <PreloadSound />
      </AppStateProvider></PaperTestGate>
      </KeyboardRoot>
    </SafeAreaProvider>
  );
}
