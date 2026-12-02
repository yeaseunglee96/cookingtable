// The email link carries a one-time token in its fragment, never in a request URL.
import { useEffect, useRef, useState } from "react";
import { Platform, ScrollView, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Button } from "../components/ui";
import * as Auth from "../lib/auth";
import { C, s } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";

type Purpose = "verify" | "reset";
export default function EmailAction() {
  const router = useRouter();
  const token = useRef("");
  const submitting = useRef(false);
  const [purpose, setPurpose] = useState<Purpose | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (token.current) return;
    if (Platform.OS !== "web") { setMessage("이 링크는 웹 브라우저에서 열어 주세요."); return; }
    const url = new URL(location.href);
    const action = url.searchParams.get("purpose");
    const value = new URLSearchParams(url.hash.slice(1)).get("token") || "";
    const clearFragment = () => { if (new URLSearchParams(location.hash.slice(1)).has("token")) history.replaceState(history.state, "", location.pathname + location.search); };
    clearFragment(); setTimeout(clearFragment, 0); setTimeout(clearFragment, 100);
    if ((action !== "verify" && action !== "reset") || !value) { setMessage("링크를 확인할 수 없어요. 새 안내를 요청해 주세요."); return; }
    token.current = value; setPurpose(action);

  }, []);
  async function submit() {
    if (!purpose || !token.current || submitting.current) return;
    const bytes = Array.from(password).reduce((n, ch) => { const cp = ch.codePointAt(0)!; return n + (cp <= 127 ? 1 : cp <= 2047 ? 2 : cp <= 65535 ? 3 : 4); }, 0);
    if (password.length < 12 || bytes > 72) { setMessage("비밀번호는 12자 이상으로, 너무 길지 않게 입력해 주세요."); return; }
    if (purpose === "reset" && password !== confirm) { setMessage("비밀번호가 서로 달라요."); return; }
    submitting.current = true; setBusy(true); setMessage("");
    try {
      const ok = await Auth.emailComplete(purpose, token.current, password);
      token.current = ""; setPassword(""); setConfirm("");
      if (ok) { setDone(true); setMessage(purpose === "verify" ? "이메일 확인을 마쳤어요. 로그인해 주세요." : "비밀번호를 바꿨어요. 로그인해 주세요."); }
      else setMessage("링크나 비밀번호를 확인할 수 없어요. 새 안내를 요청해 주세요.");
    } catch { setMessage("서버에 연결하지 못했어요. 잠시 뒤 다시 시도해 주세요."); }
    finally { submitting.current = false; setBusy(false); }
  }
  return <SafeAreaView style={s.screen}><KeyboardSafe><ScrollView contentContainerStyle={[s.page, { gap: 16 }]} keyboardShouldPersistTaps="handled">
    <Text style={s.title}>{purpose === "reset" ? "비밀번호 바꾸기" : "이메일 확인"}</Text>
    {purpose && !done && token.current ? <View style={{ gap: 12 }}>
      <Text style={s.body}>{purpose === "verify" ? "가입할 때 정한 비밀번호를 입력해 주세요." : "새 비밀번호를 정해 주세요."}</Text>
      <TextInput style={s.input} value={password} onChangeText={setPassword} secureTextEntry autoComplete={purpose === "reset" ? "new-password" : "current-password"} accessibilityLabel="비밀번호" />
      {purpose === "reset" ? <TextInput style={s.input} value={confirm} onChangeText={setConfirm} secureTextEntry accessibilityLabel="새 비밀번호 확인" placeholder="새 비밀번호 확인" placeholderTextColor={C.hint} /> : null}
      <Button title={busy ? "확인하는 중…" : purpose === "verify" ? "이메일 확인하기" : "비밀번호 바꾸기"} disabled={busy} onPress={submit} />
    </View> : null}
    {message ? <Text accessibilityRole="alert" style={s.body}>{message}</Text> : null}
    <Button title="로그인 화면으로" kind="ghost" onPress={() => router.replace("/login")} />
  </ScrollView></KeyboardSafe></SafeAreaView>;
}
