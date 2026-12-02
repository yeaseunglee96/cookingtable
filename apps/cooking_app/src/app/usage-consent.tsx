import { PAPER_TEST_MODE } from "../lib/paperTestPolicy";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Platform, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Crypto from "expo-crypto";
import { Button, Chef, Icon } from "../components/ui";
import { svcConfig } from "../lib/appsvc";
import { accessToken } from "../lib/auth";
import { consentDestination, consentEventBody, needsChoice, type ConsentEvent, type ConsentPolicy, type Decision, type Purpose } from "../lib/participationConsent";
import { C, FONT, s } from "../lib/theme";

import { consentCall as accountCall } from "../lib/consentHttp";

export default function ParticipationConsent() { return <ParticipationConsentForm/>; }
function ParticipationConsentForm() {
  const router = useRouter();
  const { next, edit } = useLocalSearchParams<{ next?: string; edit?: string }>();
  const [policy, setPolicy] = useState<ConsentPolicy | null>(null);
  const [choices, setChoices] = useState<Partial<Record<Purpose, Decision>>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<ConsentEvent[] | null>(null);
  const working = useRef(false);
  const account = useRef<string | null>(null);
  const destination = consentDestination(next);

  async function load() {
    if (working.current) return;
    working.current = true; setBusy(true); setMessage("");
    try {
      const token = await accessToken();
      if (!token) throw new Error("login");
      const p = await accountCall(token, "/me/usage-consents") as ConsentPolicy;
      if (token !== await accessToken()) throw new Error("account");
      const needed = needsChoice(p);
      account.current = token; setPolicy(p); setChoices(edit === "1" ? Object.fromEntries(p.purposes.filter(x => x.state === "granted" || x.state === "withdrawn").map(x => [x.purpose, x.state as Decision])) : {}); setPending(null);
      if (!needed.length && edit !== "1") router.replace(destination as never);
    } catch { setPolicy(null); setMessage("동의 안내를 불러오지 못했어요. 로그인과 인터넷 연결을 확인하고 다시 시도해 주세요."); }
    finally { working.current = false; setBusy(false); }
  }
  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(events?: ConsentEvent[]) {
    if (working.current || !policy) return;
    const needed = edit === "1" ? policy.purposes : needsChoice(policy);
    if (!events && needed.some(item => !choices[item.purpose])) { setMessage("각 항목에서 동의 여부를 선택해 주세요."); return; }
    const queue = events || needed.map(item => ({ purpose: item.purpose, state: choices[item.purpose]!, policy_version: policy.policy_version, client_event_id: Crypto.randomUUID() }));
    working.current = true; setBusy(true); setMessage("");
    try {
      for (const event of queue) {
        if (!account.current || account.current !== await accessToken()) throw new Error("account");
        await accountCall(account.current, `/me/usage-consents/${event.purpose}`, { method: "POST", body: JSON.stringify(consentEventBody(event)) });
      }
      if (account.current !== await accessToken()) throw new Error("account");
      const current = await accountCall(account.current!, "/me/usage-consents") as ConsentPolicy;
      if (account.current !== await accessToken()) throw new Error("account");
      if (needsChoice(current).length) { setPolicy(current); setChoices({}); setPending(null); setMessage("안내가 바뀌었어요. 다시 읽고 선택해 주세요."); return; }
      setPending(null); router.replace(destination as never);
    } catch (e) {
      if ((e as { status?: number }).status === 409) { setPolicy(null); setPending(null); setMessage("안내가 바뀌었어요. 다시 불러와 선택해 주세요."); }
      else if ((e as { status?: number }).status === 401) { setPolicy(null); setPending(null); setMessage("로그인을 다시 확인해 주세요. 저장된 선택은 다시 불러올 때 확인할 수 있어요."); }
      else if (!account.current || account.current !== await accessToken()) { setPolicy(null); setPending(null); setMessage("로그인 계정이 바뀌었어요. 다시 확인해 주세요."); }
      else { setPending(queue); setMessage("저장 결과를 확인하지 못했어요. 다시 확인해 주세요."); }
    } finally { working.current = false; setBusy(false); }
  }
  const items = policy ? edit === "1" ? policy.purposes : needsChoice(policy) : [];
  return <SafeAreaView style={s.screen}><ScrollView contentContainerStyle={{ padding: 24, gap: 20, maxWidth: 480, width: "100%", alignSelf: "center" }}>
    {/* S15P31E109-894 (K스타일 점검): a screen starts with a big title, not a small one; the handlers below are unchanged */}
    <Text accessibilityRole="header" style={s.title}>후기와 영상 소개 동의</Text>
    <Text style={s.body}>서비스 가입과는 별개의 선택이에요. 동의하지 않아도 이용할 수 있고, 설정에서 언제든 바꿀 수 있어요.</Text>
    {!policy && !busy && message ? <View style={{ alignItems: "center", paddingTop: 8 }}><Chef mood="worried" size={96} ground /></View> : null}
    {items.map(item => <View key={item.purpose} style={{ gap: 12 }}>
      <Text style={s.small}>현재: {item.state === "granted" ? "동의함" : item.state === "withdrawn" ? "동의하지 않음" : "선택 필요"} · 안내 버전 {policy?.policy_version}</Text><Text style={s.h2}>{item.purpose === "testimonial_use" ? "후기 소개" : "영상·음성 소개"}</Text>
      <Text style={[s.body, { lineHeight: 26 }]}>{item.policy_text}</Text>
      {(["granted", "withdrawn"] as Decision[]).map(value => <Pressable key={value} accessibilityRole="radio" aria-checked={choices[item.purpose] === value} accessibilityState={{ checked: choices[item.purpose] === value, disabled: busy || !!pending }} disabled={busy || !!pending} onPress={() => setChoices(old => ({ ...old, [item.purpose]: value }))} style={{ minHeight: 52, padding: 14, flexDirection: "row", alignItems: "center", gap: 10, borderWidth: 1, borderColor: choices[item.purpose] === value ? C.brand : C.line, backgroundColor: choices[item.purpose] === value ? C.brandSoft : C.card, borderRadius: 12 }}><Icon name={choices[item.purpose] === value ? "radio-button-on" : "radio-button-off"} size={22} color={choices[item.purpose] === value ? C.brand : C.ink3} /><Text style={[s.body, { color: C.ink }]}>{value === "granted" ? "동의해요" : "동의하지 않아요"}</Text></Pressable>)}
    </View>)}
    {message ? <Text accessibilityRole="alert" style={[s.body, { color: C.brand }]}>{message}</Text> : null}
    {busy ? <ActivityIndicator color={C.brand} /> : pending ? <Button title="저장 다시 확인하기" onPress={() => save(pending)} /> : policy ? <Button title="선택 저장하고 계속하기" onPress={() => save()} /> : <Button title="다시 확인하기" onPress={load} />}
    {!busy && !pending ? <Button kind="ghost" title="나중에 선택하기" onPress={() => router.replace(destination as never)} /> : null}
    {/* a way out to another screen is a link, not a third boxed button (K스타일: 테두리 버튼 남발 금지) */}
    <Pressable onPress={() => router.replace("/settings" as never)} accessibilityRole="link" style={({ pressed }) => [s.tap, { alignSelf: "center", flexDirection: "row", alignItems: "center", gap: 2 }, pressed && s.pressed]}>
      <Text style={[s.small, { fontFamily: FONT.bold, color: C.ink2 }]}>학습 활용 동의는 설정에서 확인</Text><Icon name="chevron-forward" size={14} color={C.ink2} />
    </Pressable>
  </ScrollView></SafeAreaView>;
}
