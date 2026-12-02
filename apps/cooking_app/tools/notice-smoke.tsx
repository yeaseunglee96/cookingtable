// Internal device smoke screen only. Never use this entry point for the participant APK.
// It drives the real native service with synthetic progress and makes no server/model calls.
import React, { useEffect, useRef, useState } from "react";
import { AppRegistry, Button, Text, View } from "react-native";
import { useKeepAwake } from "expo-keep-awake";
import KeepAlive from "../modules/split-keepalive";

AppRegistry.registerHeadlessTask("SplitKeepAlive", () => () => { console.log("NOTICE_NATIVE_SMOKE_821 headless task started"); return new Promise<void>(() => {}); });

const notice = (progress: number) => ({ title: "알림 기능 검증 · 합성 진행", body: `홈 화면에서도 갱신 확인 ${progress}%`, sub: "검증 전용 · 서버 요청 없음", progress, indeterminate: false,
  url: "", since: Date.now(), closeTitle: "", closeBody: "", segments: [100, 100, progress, 0] });

export default function NoticeSmoke() {
  useKeepAwake();
  const [value, setValue] = useState(10);
  const [state, setState] = useState("네이티브 서비스 확인 전");
  const running = useRef(false);
  useEffect(() => {
    const native = KeepAlive;
    if (!native) { setState("FAIL: native module missing"); return; }
    if (!native.waitForUpdate) { setState("FAIL: native polling wait missing"); return; }
    const wait = native.waitForUpdate.bind(native);
    let active = true;
    let progress = 10;
    void (async () => {
      while (active) {
        await wait(1500);
        if (!active) return;
        progress = progress >= 90 ? 10 : progress + 5;
        if (running.current) native.update(notice(progress));
        setValue(progress);
      }
    })().catch(() => { if (active) setState("FAIL: native wait rejected"); });
    return () => { active = false; native.finish(null); };
  }, []);
  return <View style={{ flex: 1, justifyContent: "center", padding: 28, gap: 18, backgroundColor: "#FBF7F3" }}>
    <Text style={{ fontSize: 24 }}>알림 기능 검증</Text>
    <Text>NOTICE_NATIVE_SMOKE_821</Text>
    <Text>{state} · {value}%</Text>
    <Text>합성 진행률입니다. 영상 전송·분석·기록 변경은 없습니다.</Text>
    <Button title="알림 검증 시작" onPress={() => { running.current = !!KeepAlive?.start(notice(value)); setState(running.current ? "실제 네이티브 서비스 실행 중" : "FAIL: start refused"); }} />
    <Button title="알림 검증 마치기" onPress={() => { running.current = false; KeepAlive?.finish(null); setState("검증 종료"); }} />
  </View>;
}
