import { PAPER_TEST_MODE } from "../lib/paperTestPolicy";
// 로그인 (S15P31E109-334): its own screen instead of buttons inside 설정. Logging in also connects to the team server,
// then goes back to where it was opened from (?next=, home by default).
//   phone: the login comes back here as a promise.  web: the page leaves for Kakao/Google (네이버 로그인은 S15P31E109-786에서 뺐다) and returns to /app/login?next=...
import { useLocalSearchParams, useRouter } from "expo-router";
import { afterLoginTarget, goBack } from "../lib/nav";
import { useEffect, useState } from "react";
import { ActivityIndicator, Linking, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BrandLogo, Button, Icon } from "../components/ui";
import { joinAfterLogin } from "../lib/appsvc";
import { useApp } from "../lib/state";
import * as Auth from "../lib/auth";
import { finishOnboarding } from "../lib/onboard";
import { C, s } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";

const LEGAL = "https://k15e109.p.ssafy.io/legal";

export default function Login() {
  const router = useRouter();
  const { restoreFromService } = useApp();
  // first=1: opened right after the first recipe card was saved (-412), so it says so and offers "later"
  // onboard=1 (S15P31E109-434, wireframe v3 09): the last of the first-visit pages, with "로그인 없이 둘러볼게요" and no X
  const { next, first, onboard } = useLocalSearchParams<{ next?: string; first?: string; onboard?: string }>();
  const word = onboard ? "시작하기" : "계속하기";
  async function browse() { await finishOnboarding(); router.replace("/"); }
  const to = afterLoginTarget(next);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(Auth.loginFailed() ? "로그인하지 못했어요. 다시 시도해 주세요" : "");

  async function finish() {
    setBusy(true);
    await finishOnboarding();
    // connecting can fail (server down); the login itself still counts and 설정 can connect again later
    await joinAfterLogin().catch(() => {});
    await restoreFromService();
    if (router.canDismiss()) router.dismissAll();
    // S15P31E109-760: straight to where the login was opened from. It used to open the recruitment participation page first
    // (제품 책임자 결정); that page is reached from 설정 › 참여와 활용 동의 and by nothing else
    router.replace(to as never);
  }
  // web: back from Kakao/Google with a login (or already logged in)
  useEffect(() => { Auth.accessToken().then((t) => { if (t) finish(); }); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function login(provider: "kakao" | "google") {
    setMsg(""); setBusy(true);
    const ok = await Auth.login(provider, `/app/login?next=${encodeURIComponent(to)}`).catch(() => false);
    if (ok) return finish();
    setBusy(false);
    if (Auth.loginFailed()) setMsg("로그인하지 못했어요. 다시 시도해 주세요");
  }

  return (
    <SafeAreaView style={s.screen}>
      <KeyboardSafe><ScrollView contentContainerStyle={st.wrap} keyboardShouldPersistTaps="handled">
        {onboard ? <View style={{ height: 44 }} /> : (
          <Pressable onPress={() => goBack(router)} style={({ pressed }) => [st.close, pressed && s.pressed]} accessibilityRole="button" accessibilityLabel="닫기">
            <Icon name="close" size={24} color={C.ink2} />
          </Pressable>
        )}
        {/* the team's logo, not a stand-in chef and wordmark (진미리) */}
        <View style={st.center}>
          <BrandLogo width={240} />
          {onboard ? <Text style={[s.body, { textAlign: "center" }]}>찍기만 하면 내 요리가 레시피가 돼요</Text> : (
            <>
              <Text style={[s.h2, { textAlign: "center" }]}>{first ? "첫 레시피 카드를 저장했어요!" : "로그인하고 기록을 지켜요"}</Text>
              <Text style={[s.small, { textAlign: "center" }]}>휴대폰을 바꿔도 내 요리 기록이{"\n"}그대로 남아요</Text>
            </>
          )}
        </View>
        {/* S15P31E109-929: the note "로그인만으로 … 동의하지 않아요. 원할 때 설정에서 …" is gone: 설정 no longer has those choices (-929) and every
            uploaded video is used for training since S15P31E109-923 */}
        {busy ? (
          <View style={{ alignItems: "center", gap: 8, paddingVertical: 24 }}><ActivityIndicator color={C.brand} /><Text style={s.small}>로그인하는 중…</Text></View>
        ) : Auth.loginSupported ? (
          <View style={{ gap: 10 }}>
            {/* S15P31E109-934 (장효준 결정 11/17): no way to sign up in the app; joining happens on the recruitment page (Google·Kakao only).
                S15P31E109-935 (장효준 지시 11/17): the email logins are gone too: the test (local) one and the server-gated email one with
                its password recovery. Every test account is a Google account, and with no email sign-up anywhere no one has an email account to
                log in with. Only Kakao and Google are left. (The links in verification/reset mail still open app/email-action.tsx.) */}
            <Pressable style={({ pressed }) => [st.sso, { backgroundColor: "#fee500" }, pressed && s.pressedCard]} onPress={() => login("kakao")} accessibilityRole="button">
              <Icon name="chatbubble" size={18} color="#191600" /><Text style={[st.ssoText, { color: "#191600" }]}>카카오로 {word}</Text>
            </Pressable>
            <Pressable style={({ pressed }) => [st.sso, { backgroundColor: C.card, borderWidth: 1, borderColor: C.line }, pressed && s.pressedCard]} onPress={() => login("google")} accessibilityRole="button">
              <Icon name="logo-google" size={18} color={C.ink} /><Text style={st.ssoText}>Google로 {word}</Text>
            </Pressable>
            {onboard ? (
              <Pressable onPress={browse} accessibilityRole="button" style={({ pressed }) => [st.later, pressed && { opacity: 0.6 }]}>
                <Text style={st.laterText}>로그인 없이 둘러볼게요</Text>
              </Pressable>
            ) : first ? (
              <Pressable onPress={() => router.replace(to as never)} accessibilityRole="button" style={({ pressed }) => [st.later, pressed && { opacity: 0.6 }]}>
                <Text style={st.laterText}>나중에 할게요</Text>
              </Pressable>
            ) : null}
            {msg ? <Text style={[s.small, { textAlign: "center", color: C.brand }]}>{msg}</Text> : null}
            {!PAPER_TEST_MODE ? <Text style={[s.small, { textAlign: "center", lineHeight: 18 }]}>
              {onboard ? "시작하면" : "계속하면"} <Text style={st.link} onPress={() => Linking.openURL(`${LEGAL}/terms`)}>이용약관</Text>과{" "}
              <Text style={st.link} onPress={() => Linking.openURL(`${LEGAL}/privacy`)}>개인정보 처리방침</Text>에 동의하게 돼요.
            </Text> : null}
          </View>
        ) : (
          <View style={{ gap: 10 }}><Text style={[s.small, { textAlign: "center" }]}>이 환경에서는 로그인할 수 없어요.</Text><Button kind="ghost" title={onboard ? "로그인 없이 둘러볼게요" : "돌아가기"} onPress={onboard ? browse : () => router.replace("/")} /></View>
        )}
      </ScrollView></KeyboardSafe>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  wrap: { flexGrow: 1, width: "100%", maxWidth: 480, alignSelf: "center", padding: 24, gap: 16 },
  close: { alignSelf: "flex-end", padding: 6 },
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  sso: { height: 52, borderRadius: 14, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  ssoText: { fontSize: 16, fontWeight: "700", color: C.ink },
  link: { textDecorationLine: "underline", color: C.ink2 },
  later: { height: 48, alignItems: "center", justifyContent: "center" },
  laterText: { fontSize: 15, fontWeight: "600", color: C.ink2 },
});
