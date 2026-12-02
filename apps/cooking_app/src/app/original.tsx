// 보관된 원본 영상 받는 화면 (S15P31E109-938, 장효준 결정: 시안 B안). 로그아웃(-936)으로 휴대폰 영상이 지워진 기록으로 숏폼을 만들면
// 공유 화면(share/[kind].tsx)의 숏폼 버튼이 이 화면을 연다. 서버에 보관된 원본을 막대와 남은 시간을 보이며 받아 기록 영상으로 다시 두고,
// 다 받으면 그 자리에서 숏폼 만들기(shortJobStore.startShort)를 시작하고 공유 화면으로 돌아간다. "그만 받기"·뒤로는 받기를 멈추고
// 받던 임시 파일을 지운다(serveroriginal.restoreVideo). 문구와 계산은 lib/originalfetch.ts.
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Loading } from "../components/Loading";
import { Missing } from "../components/Missing";
import { StageArt } from "../components/StageArt";
import { BackBar, Button, toast } from "../components/ui";
import { goBack } from "../lib/nav";
import { NOWHERE_TEXT, RESTORE_FAILED_TEXT } from "../lib/originalcore";
import { amountLine, fraction, remainLine, whyLine } from "../lib/originalfetch";
import { restoreVideo } from "../lib/serveroriginal";
import { startShort } from "../lib/shortJobStore";
import { useApp } from "../lib/state";
import { toneOf } from "../lib/style";
import { C, FONT, s } from "../lib/theme";

export default function OriginalScreen() {
  const router = useRouter();
  const { id, tone, voice = "" } = useLocalSearchParams<{ id: string; tone?: string; voice?: string }>();
  const { data, ready } = useApp();
  const rec = data.records.find((r) => r.id === id);
  const [got, setGot] = useState(0);
  const [total, setTotal] = useState(0);
  const [startedAt, setStartedAt] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  const [failed, setFailed] = useState("");
  const [attempt, setAttempt] = useState(0);
  const stop = useRef<AbortController | null>(null);
  const back = () => goBack(router, { pathname: "/share/[kind]", params: { kind: "video", id: id ?? "" } });

  useEffect(() => {
    if (!rec) return;
    const ctl = new AbortController();
    stop.current = ctl;
    setGot(0); setTotal(0); setFailed(""); setStartedAt(Date.now()); setNow(Date.now());
    (async () => {
      let uri: string | null;
      try {
        uri = await restoreVideo(rec.id, undefined, {
          signal: ctl.signal,
          // 첫 알림(0바이트)은 서버에 물어본 뒤 받기를 막 시작할 때: 속도는 그때부터 잰다
          onProgress: (g, t) => { if (ctl.signal.aborted) return; if (!g) { setStartedAt(Date.now()); setNow(Date.now()); } setGot(g); setTotal(t); },
        });
      } catch {
        if (!ctl.signal.aborted) setFailed(RESTORE_FAILED_TEXT);
        return;
      }
      if (ctl.signal.aborted) return;
      if (!uri) { setFailed(NOWHERE_TEXT); return; }
      // 다 받았다: 공유 화면의 숏폼 버튼을 누른 것과 같은 일을 하고 그 화면으로 돌아간다(진행은 그 화면과 홈 카드가 보인다)
      if (startShort(rec, toneOf(tone ?? ""), voice) === "busy") toast("다른 숏폼을 아직 만들고 있어요. 끝난 뒤에 만들어 주세요");
      back();
    })();
    return () => ctl.abort();   // 뒤로 가기(버튼·휴대폰 뒤로 키)도 그만 받기
  }, [rec?.id, attempt]); // eslint-disable-line react-hooks/exhaustive-deps

  // 남은 시간을 1초마다 다시 잰다(받기 알림이 뜸할 때도 시간은 흐른다)
  useEffect(() => {
    if (failed) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [failed]);

  if (!rec) return ready ? <Missing title="기록을 찾을 수 없어요" body="지웠거나, 다른 기기에서 만든 기록일 수 있어요." toRecords /> : <Loading />;
  const quit = () => { stop.current?.abort(); back(); };
  const pct = Math.round(fraction(got, total) * 100);
  const elapsedS = (now - startedAt) / 1000;

  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <View style={[s.page, { paddingTop: 12, flex: 1, paddingBottom: 20 }]}>
        <BackBar title="숏폼 만들기" onBack={quit} />
        <View style={st.middle}>
          <StageArt kind={failed ? "warn" : "upload"} size={132} />
          <View style={{ gap: 8, alignItems: "center" }}>
            <Text style={st.title}>{failed ? "원본 영상을 받지 못했어요" : "보관된 원본 영상을 받고 있어요"}</Text>
            <Text style={[s.body, { textAlign: "center" }]}>{failed || whyLine(rec.dish)}</Text>
          </View>
          {failed ? null : (
            <View style={{ width: "100%", gap: 8 }} accessible accessibilityRole="progressbar"
              accessibilityLabel={`원본 영상 받는 중, ${amountLine(got, total)}, ${remainLine(got, total, elapsedS)}`}
              accessibilityValue={{ min: 0, max: 100, now: pct }}>
              <View style={st.bar}><View style={[st.barIn, { width: `${pct}%` }]} /></View>
              <View style={[s.row, { justifyContent: "space-between" }]}>
                <Text style={st.meta}>{amountLine(got, total)}</Text>
                <Text style={st.meta}>{remainLine(got, total, elapsedS)}</Text>
              </View>
            </View>
          )}
          {failed ? null : (
            <View style={st.note}>
              <Text style={st.noteText}>받은 영상은 이 휴대폰에 다시 저장돼요. 다음부터는 받지 않고 바로 만들어요.</Text>
            </View>
          )}
        </View>
        <View style={{ gap: 10 }}>
          {failed ? (
            <>
              {failed === RESTORE_FAILED_TEXT ? <Button title="다시 받기" icon="refresh" onPress={() => setAttempt((n) => n + 1)} /> : null}
              <Button kind="ghost" title="돌아가기" onPress={back} />
            </>
          ) : (
            <>
              <Text style={[s.small, { textAlign: "center" }]}>다 받으면 바로 숏폼을 만들기 시작해요</Text>
              <Button kind="ghost" title="그만 받기" onPress={quit} />
            </>
          )}
        </View>
      </View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  middle: { flex: 1, alignItems: "center", justifyContent: "center", gap: 22, paddingHorizontal: 8 },
  title: { fontSize: 22, fontFamily: FONT.bold, color: C.ink, letterSpacing: -0.4, textAlign: "center" },
  bar: { height: 10, borderRadius: 5, backgroundColor: C.sunk, overflow: "hidden" },
  barIn: { height: 10, borderRadius: 5, backgroundColor: C.brand },
  meta: { fontFamily: FONT.regular, fontSize: 14, color: C.ink2 },
  note: { width: "100%", backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 12, paddingVertical: 12, paddingHorizontal: 14 },
  noteText: { fontFamily: FONT.regular, fontSize: 13, color: C.ink2, lineHeight: 20 },
});
