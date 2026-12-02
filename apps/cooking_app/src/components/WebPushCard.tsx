// S15P31E109-941: the "분석이 끝나면 알려 드릴까요?" card of the web app. Only on the web, and only when the server sends web notices.
// iPhone Safari cannot get them in a tab, so there the card says how to add the app to the Home Screen and send from there; in the
// Home Screen app it is one button. Large type, for the participants in their 50s and 60s the send screen is built for.
import { useEffect, useState } from "react";
import { Platform, StyleSheet, Text, View } from "react-native";
import { Button } from "./ui";
import { askWebPermission, registerAnalysisNotifications, webEnv, webPushKey } from "../lib/analysisNotifications";
import { webPushView, type WebPushView } from "../lib/webpushcore";
import { C, FONT } from "../lib/theme";

/** when: "before" on the first send screen (it is not too late to switch to the Home Screen app), "after" once the video is up */
export function WebPushCard({ when }: { when: "before" | "after" }) {
  const [view, setView] = useState<WebPushView>("hidden");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (Platform.OS !== "web") return;
    let live = true;
    void webPushKey().then((key) => {
      if (!live) return;
      const v = webPushView(webEnv(), !!key);
      setView(v);
      // already allowed: refresh the subscription quietly so this video's notice reaches this phone
      if (v === "on") void registerAnalysisNotifications(false);
    });
    return () => { live = false; };
  }, []);

  function turnOn() {
    if (busy) return;
    setBusy(true);
    // the permission question first, inside the tap (see askWebPermission)
    void askWebPermission().then(async (p) => {
      if (p !== "granted") { setView(p === "denied" ? "blocked" : "ask"); return; }
      const r = await registerAnalysisNotifications(false);
      if (r === "registered") { setView("on"); setNote(""); }
      else setNote("알림을 켜지 못했어요. 잠시 뒤 다시 눌러 주세요. 결과는 홈 화면에서도 볼 수 있어요.");
    }).finally(() => setBusy(false));
  }

  if (view === "hidden") return null;
  if (view === "home_screen_first") {
    if (when === "after") return <View style={st.box}><Text style={st.title}>이번 영상은 이 화면에서 확인해 주세요</Text>
      <Text style={st.body}>아이폰은 홈 화면에 추가한 쿠킹테이블에서만 끝났다는 알림을 받을 수 있어요. 다음 영상은 홈 화면 아이콘으로 열어서 보내면 알림이 와요.</Text></View>;
    return <View style={st.box} accessibilityRole="summary">
      <Text style={st.title}>끝나면 알림을 받고 싶다면</Text>
      <Text style={st.body}>아이폰은 홈 화면에 추가한 쿠킹테이블에서만 알림이 와요.</Text>
      <Text style={st.body}>{"1. 아래쪽 공유 버튼(네모에 위쪽 화살표)을 눌러요\n2. '홈 화면에 추가'를 눌러요\n3. 홈 화면의 쿠킹테이블을 열고, 다시 로그인한 뒤 거기서 영상을 보내요"}</Text>
      <Text style={st.small}>여기서 보내도 분석은 돼요. 알림만 오지 않아요.</Text>
    </View>;
  }
  if (view === "blocked") return <View style={st.box}><Text style={st.title}>알림이 꺼져 있어요</Text>
    <Text style={st.body}>설정 › 알림 › 쿠킹테이블에서 켤 수 있어요. 켜지 않아도 홈 화면에서 결과를 볼 수 있어요.</Text></View>;
  if (view === "on") return <Text style={st.small} accessibilityLiveRegion="polite">분석이 끝나면 알림으로 알려 드려요.</Text>;
  return <View style={st.box}>
    <Text style={st.title}>분석이 끝나면 알려 드릴까요?</Text>
    <Text style={st.body}>몇 분 걸려요. 알림을 켜 두면 이 화면을 닫고 기다려도 돼요.</Text>
    <Button title={busy ? "켜는 중…" : "완료 알림 켜기"} icon="notifications-outline" onPress={turnOn} disabled={busy} />
    {note ? <Text style={st.small}>{note}</Text> : null}
  </View>;
}

const st = StyleSheet.create({
  box: { backgroundColor: C.card, borderRadius: 14, borderWidth: 1, borderColor: C.line, padding: 16, gap: 8 },
  title: { fontFamily: FONT.bold, fontSize: 18, lineHeight: 26, color: C.ink },
  body: { fontFamily: FONT.regular, fontSize: 17, lineHeight: 25, color: C.ink2 },
  small: { fontFamily: FONT.regular, fontSize: 15, lineHeight: 22, color: C.ink3 },
});
