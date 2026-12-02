import { PAPER_TEST_CAMPAIGN, PAPER_TEST_MODE, voiceConsentFields, voiceStatusPath } from "../lib/paperTestPolicy";
// 내 목소리 (S15P31E109-549): 앱에서 녹음하거나(S15P31E109-890) 녹음 앱으로 만든 파일을 올리면 숏폼 해설을 내 목소리로 읽어 준다.
// 마이크는 「앱에서 녹음하기」를 누른 때만 쓴다. 동의 문장을 읽은 녹음이어야 하고, 언제든 지울 수 있다.
import * as DocumentPicker from "expo-document-picker";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BackBar, Button, Toggle, toast } from "../components/ui";
import { VoiceRecorder } from "../components/VoiceRecorder";
import { MAX_READ_S } from "../lib/voicerec";
import { Platform } from "react-native";
import { call } from "../lib/appsvc";
import { goBack } from "../lib/nav";
import { checkAudio, statusError, uploadError, type MyVoiceStatus, type PickedAudio } from "../lib/myvoice";
import { withMine, type VoicePref } from "../lib/shortvoice";
import { C, s } from "../lib/theme";
import { loadVoice, saveVoice } from "../lib/voice";

const myVoiceStatus = (): Promise<MyVoiceStatus> => call(voiceStatusPath(PAPER_TEST_MODE,PAPER_TEST_CAMPAIGN));
const deleteMyVoice = () => call("/publish/voice/mine", { method: "DELETE" });
async function registerMyVoice(a: PickedAudio): Promise<{ registered: boolean; seconds: number }> {
  const form = new FormData();
  if (Platform.OS === "web") form.append("audio", a.file ?? (await (await fetch(a.uri)).blob()), a.name);
  else form.append("audio", { uri: a.uri, name: a.name, type: a.mimeType || "audio/mp4" } as unknown as Blob);
  const consent=voiceConsentFields(PAPER_TEST_MODE,PAPER_TEST_CAMPAIGN);
  form.append("consent",consent.consent);
  if (consent.paper_test_campaign_id) form.append("paper_test_campaign_id",consent.paper_test_campaign_id);
  return call("/publish/voice/mine", { method: "PUT", body: form });
}

export default function MyVoice() {
  const router = useRouter();
  const [st, setSt] = useState<MyVoiceStatus | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const loadingRef = useRef(false);
  const [picked, setPicked] = useState<PickedAudio | null>(null);
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState("");
  const [pref, setPref] = useState<VoicePref | null>(null);
  const [recKey, setRecKey] = useState(0);        // S15P31E109-890: 올리고 나면(또는 파일을 고르면) 녹음 화면을 새로 열어 쓰던 녹음 파일을 지운다
  const [recBusy, setRecBusy] = useState(false);  // 마이크를 묻거나 녹음하는 동안 다른 버튼을 잠근다
  const reload = async () => {
    if (loadingRef.current) return;
    loadingRef.current = true; setLoading(true);
    try { setSt(await myVoiceStatus()); setFailure(null); }
    catch (error) { setFailure(statusError(error)); }
    finally { loadingRef.current = false; setLoading(false); }
  };
  useEffect(() => { reload(); loadVoice().then(setPref); }, []);

  async function pick() {
    const r = await DocumentPicker.getDocumentAsync({ type: ["audio/*"], copyToCacheDirectory: true, multiple: false }).catch(() => null);
    const a = r && !r.canceled ? r.assets[0] : null;
    if (!a) return;
    const audio: PickedAudio = { uri: a.uri, name: a.name || "녹음 파일", mimeType: a.mimeType, size: a.size, file: (a as { file?: Blob }).file ?? null };
    const bad = checkAudio(audio);
    if (bad) { toast(bad, { tone: "error" }); return; }
    setPicked(audio); setRecKey((k) => k + 1);
  }
  async function upload() {
    if (!picked || (!PAPER_TEST_MODE && !agree)) return;
    setBusy("올리는 중…");
    try {
      await registerMyVoice(picked);
      toast("내 목소리를 등록했어요");
      setPicked(null); setAgree(false); setRecKey((k) => k + 1);
      await reload();
      if (pref && !pref.mine) { const p = withMine(pref, true); setPref(p); saveVoice(p); }
    } catch (e) {
      const status=(e as { status?: number }).status;
      toast(PAPER_TEST_MODE && status===400 ? "테스트 모집 정책을 확인하지 못했어요. 나중에 다시 시도해 주세요" : uploadError(status), { tone: "error" });
    } finally { setBusy(""); }
  }
  async function remove() {
    setBusy("지우는 중…");
    try {
      await deleteMyVoice();
      if (pref?.mine) { const p = withMine(pref, false); setPref(p); saveVoice(p); }
      toast("내 목소리를 지웠어요");
      await reload();
    } catch { toast("지우지 못했어요. 잠시 뒤 다시 해 주세요", { tone: "error" }); } finally { setBusy(""); }
  }
  const useMine = (on: boolean) => { if (!pref) return; const p = withMine(pref, on); setPref(p); saveVoice(p); };

  return (
    <SafeAreaView style={s.screen}>
      <View style={[s.page, { paddingBottom: 0, gap: 0 }]}><BackBar title="내 목소리" onBack={() => goBack(router, "/settings")} /></View>
      <ScrollView contentContainerStyle={[s.page, { gap: 16 }]}>
        <Text style={s.title}>숏폼을 내 목소리로</Text>
        <Text style={s.body}>짧게 녹음한 내 목소리로 숏폼 자막을 읽어 드려요. 앱에서 바로 녹음하거나, 녹음 앱으로 만든 파일을 골라도 돼요.</Text>
        {failure ? <View style={{ gap: 8 }}><Text style={[s.body, { color: C.brandInk }]}>{failure}</Text><Button title={loading ? "확인 중…" : "다시 확인하기"} onPress={reload} disabled={loading} /></View> : null}

        {st?.registered ? (
          <View style={[s.card, { gap: 10 }]}>
            <Text style={s.body}>✅ 등록됨 · {Math.round(st.seconds ?? 0)}초 녹음</Text>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <View style={{ flex: 1 }}><Text style={s.body}>숏폼을 내 목소리로 읽기</Text><Text style={s.small}>끄면 고른 기본 목소리로 읽어요</Text></View>
              <Toggle value={!!pref?.mine} onValueChange={useMine} disabled={!pref || !!busy} accessibilityLabel="숏폼을 내 목소리로 읽기" />
            </View>
            {!st.worker_online ? <Text style={s.small}>지금은 목소리 작업기가 꺼져 있어요. 그동안은 기본 목소리로 만들어요.</Text> : null}
            <Text style={s.small}>아래에서 다시 녹음해 등록하면 지금 목소리가 바뀌어요.</Text>
            <Button title="내 목소리 지우기" kind="ghost" onPress={remove} disabled={!!busy} />
          </View>
        ) : null}

        {st ? (
          <View style={[s.card, { gap: 10 }]}>
            <Text style={s.body}>1. 조용한 곳에서 이 문장을 그대로 읽어 주세요 ({MAX_READ_S}초 안쪽)</Text>
            <Text style={[s.body, { fontWeight: "700", color: C.brandInk }]}>“{st.prompt_text}”</Text>
            <Text style={s.small}>휴대폰을 입에서 한 뼘(15~20cm) 떨어뜨리고, 에어컨·선풍기는 꺼 주세요. 평소 말투(사투리도 좋아요)로 읽으면 그 말투를 따라 해요.</Text>
            <Text style={s.body}>2. 앱에서 녹음하거나, 녹음한 파일을 골라 주세요</Text>
            {Platform.OS !== "web" ? <VoiceRecorder key={recKey} disabled={!!busy} shortPrompt={st.prompt_text.length < 25} onReady={setPicked} onBusy={setRecBusy} /> : null}
            <Button title={picked && !picked.recorded ? `고른 파일: ${picked.name}` : "녹음 파일 고르기"} kind={picked && !picked.recorded ? "ghost" : Platform.OS === "web" ? "primary" : "ghost"} onPress={pick} disabled={!!busy || recBusy} />
            {!PAPER_TEST_MODE ? <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <View style={{ flex: 1 }}><Text style={s.body}>3. 동의</Text><Text style={s.small}>{st.consent_text} 내 목소리 녹음은 숏폼 해설을 만드는 데만 쓰고, 지우면 바로 없어져요.</Text></View>
              <Toggle value={agree} onValueChange={setAgree} disabled={!!busy} accessibilityLabel="목소리 사용 동의" />
            </View> : <Text style={s.small}>종이 안내문에 따른 테스트 정책을 적용해요. 녹음은 등록 버튼을 누를 때만 보내요.</Text>}
            <Button title={busy || (picked?.recorded ? "이걸로 등록" : "내 목소리 올리기")} onPress={upload} disabled={!picked || (!PAPER_TEST_MODE && !agree) || !!busy || recBusy} />
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
