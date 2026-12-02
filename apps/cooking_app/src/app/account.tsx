// 받을 계좌 등록 (S15P31E109-510, handed over from 484): bank, account number and holder name go to the server once
// (PUT /rewards/payout-method), which keeps them encrypted. This phone keeps none of it. After saving, an operator checks
// the account and the age (본인·성인 확인) by hand, so the money cannot be taken until both are done.
import { useRouter } from "expo-router";
import { useState } from "react";
import { Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BackBar, Button, toast } from "../components/ui";
import { savePayoutMethod } from "../lib/appsvc";
import { BANKS, rewardError, validAccount } from "../lib/cashpoints";
import { C, s } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";

export default function Account() {
  const router = useRouter();
  const [bank, setBank] = useState("");
  const [num, setNum] = useState("");
  const [holder, setHolder] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const ok = validAccount(bank, num, holder);
  const back = () => (router.canGoBack() ? router.back() : router.replace("/points"));
  async function save() {
    if (!ok || busy) return;
    setBusy(true); setErr("");
    try {
      await savePayoutMethod(bank, num, holder);
      setNum("");   // the number leaves memory as soon as it is sent
      toast("계좌를 등록했어요", { sub: "확인이 끝나면 받을 수 있어요" });
      back();
    } catch (e) {
      setErr(rewardError((e as { code?: string }).code));
    } finally { setBusy(false); }
  }
  const noOutline = Platform.OS === "web" ? ({ outlineStyle: "none" } as object) : null;
  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <KeyboardSafe><ScrollView contentContainerStyle={[s.page, { paddingTop: 8 }]} keyboardShouldPersistTaps="handled">
        {/* S15P31E109-894: the shared "← 화면 이름" bar, like every other pushed screen */}
        <BackBar title="받을 계좌" onBack={back} />
        <Text style={st.lead}>본인 이름의 계좌만 등록할 수 있어요.{"\n"}등록하면 담당자가 본인·성인 확인을 해요.</Text>
        <Text style={st.label}>은행</Text>
        <View style={st.banks}>
          {BANKS.map(([code, name]) => (
            <Pressable key={code} onPress={() => setBank(code)} accessibilityRole="radio" accessibilityLabel={name} accessibilityState={{ selected: bank === code }}
              style={({ pressed }) => [st.bank, bank === code && st.bankOn, pressed && s.pressed]}>
              <Text style={[st.bankText, bank === code && { color: C.brandInk, fontWeight: "700" }]}>{name}</Text>
            </Pressable>
          ))}
        </View>
        <Text style={st.label}>계좌번호</Text>
        <TextInput value={num} onChangeText={(t) => setNum(t.replace(/[^0-9]/g, "").slice(0, 20))} keyboardType="number-pad" placeholder="숫자만 (- 없이)" placeholderTextColor={C.hint}
          style={[st.input, noOutline]} accessibilityLabel="계좌번호" autoComplete="off" />
        <Text style={st.label}>예금주</Text>
        <TextInput value={holder} onChangeText={(t) => setHolder(t.slice(0, 40))} placeholder="통장에 적힌 이름" placeholderTextColor={C.hint}
          style={[st.input, noOutline]} accessibilityLabel="예금주" autoComplete="off" />
        {err ? <Text style={st.err} accessibilityRole="alert">{err}</Text> : null}
        <Button big title={busy ? "등록하는 중…" : "계좌 등록하기"} onPress={save} disabled={!ok || busy} style={{ marginTop: 8 }} />
        <Text style={st.small}>계좌를 바꾸면 확인을 처음부터 다시 받아요. 계좌번호는 이 휴대폰에 남지 않아요.</Text>
      </ScrollView></KeyboardSafe>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  lead: { fontSize: 17, lineHeight: 25, color: C.ink },
  label: { fontSize: 16, fontWeight: "700", color: C.ink, marginTop: 6 },
  banks: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  bank: { minHeight: 48, paddingHorizontal: 14, borderRadius: 12, borderWidth: 1, borderColor: C.line, backgroundColor: C.card, justifyContent: "center" },
  bankOn: { borderColor: C.brand, backgroundColor: C.brandSoft },
  bankText: { fontSize: 16, color: C.ink },
  input: { height: 56, borderRadius: 12, borderWidth: 1, borderColor: C.line, paddingHorizontal: 14, fontSize: 18, color: C.ink, backgroundColor: C.card },
  err: { fontSize: 16, fontWeight: "700", color: "#c8443a" },
  small: { fontSize: 15, lineHeight: 21, color: C.ink2 },
});
