import { PAPER_TEST_MODE } from "../lib/paperTestPolicy";
// Optional presentation consent is separate from training, reviews and rewards.
import { useCallback, useRef, useState } from "react";
import { useFocusEffect } from "expo-router";
import { Text, View } from "react-native";
import * as Crypto from "expo-crypto";
import { Button } from "./ui";
import { call } from "../lib/appsvc";
import { accessToken } from "../lib/auth";
import { C, s } from "../lib/theme";

type Purpose = "testimonial_use" | "video_use";
type Item = { purpose: Purpose; policy_text: string; state: "unanswered" | "granted" | "withdrawn" | "reconfirmation_required"; last_event?: { policy_version?: string } | null };
type Policy = { policy_version: string; purposes: Item[] };
type Pending = { purpose: Purpose; state: "granted" | "withdrawn"; policy_version: string; client_event_id: string; token: string };

export function UsageConsent() {
  return <UsageConsentForm/>;
}
function UsageConsentForm() {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const policyToken = useRef<string | null>(null);
  async function refresh(expected?: string) {
    try {
      const token = expected ?? await accessToken();
      if (!token) throw new Error("login");
      const current = await call("/me/usage-consents", {}, undefined, { expectedToken: token });
      policyToken.current = token; setPolicy(current); setMessage("");
    } catch { policyToken.current = null; setPolicy(null); setMessage("동의 상태를 확인하지 못했어요. 계정과 연결을 확인하고 다시 열어 주세요."); }
  }
  useFocusEffect(useCallback(() => { refresh(); }, []));
  async function send(p: Pending) {
    if (busy) return;
    setBusy(true); setMessage("");
    try {
      await call(`/me/usage-consents/${p.purpose}`, { method: "POST", body: JSON.stringify({ client_event_id: p.client_event_id, state: p.state, policy_version: p.policy_version }) }, undefined, { expectedToken: p.token });
      setPending(null); await refresh(p.token);
    } catch (e) {
      if ((e as { status?: number }).status === 409) { setPending(null); await refresh(p.token); setMessage("안내가 바뀌었어요. 다시 읽고 선택해 주세요."); }
      else { setPending(p); setPolicy(null); setMessage("저장 여부를 확인하지 못했어요. 같은 계정인지 확인한 뒤 다시 확인해 주세요."); }
    } finally { setBusy(false); }
  }
  return <View style={{ gap: 12, paddingVertical: 12 }}>
    <Text style={s.h2}>후기와 영상 소개 동의 (선택)</Text>
    <Text style={s.small}>검수·만족도·리워드와 관계없이 고를 수 있어요. 동의해도 영상이 자동으로 전송되거나 공개되지는 않아요.</Text>
    {policy?.purposes.map((item) => {
      // An earlier grant is not a grant to a new policy, including responses from an older server.
      const needsReview = item.state === "reconfirmation_required" || (item.state === "granted" && item.last_event?.policy_version !== policy.policy_version);
      const mayWithdraw = item.state === "granted" || needsReview;
      const mayGrant = item.state !== "granted" || needsReview;
      return <View key={item.purpose} style={{ gap: 8, paddingVertical: 8 }}>
        <Text style={s.body}>{item.policy_text}</Text>
        <Text style={s.small}>현재 상태: {needsReview ? "안내가 바뀌어 다시 선택이 필요해요" : item.state === "granted" ? "동의함" : item.state === "withdrawn" ? "동의 철회함" : "선택하지 않음"} · 안내 버전 {policy.policy_version}</Text>
        {mayGrant ? <Button small kind="ghost" title={item.purpose === "testimonial_use" ? "후기 소개에 동의하기" : "영상·음성 소개에 동의하기"} disabled={busy || !!pending} onPress={() => { if (policyToken.current) void send({ purpose: item.purpose, state: "granted", policy_version: policy.policy_version, client_event_id: Crypto.randomUUID(), token: policyToken.current }); }} /> : null}
        {mayWithdraw ? <Button small kind="ghost" title={item.purpose === "testimonial_use" ? "후기 소개 동의 철회" : "영상·음성 소개 동의 철회"} disabled={busy || !!pending} onPress={() => { if (policyToken.current) void send({ purpose: item.purpose, state: "withdrawn", policy_version: policy.policy_version, client_event_id: Crypto.randomUUID(), token: policyToken.current }); }} /> : null}
      </View>;
    })}
    {message ? <Text accessibilityRole="alert" style={[s.small, { color: C.brand }]}>{message}</Text> : null}
    {pending ? <Button small title="저장 다시 확인하기" disabled={busy} onPress={() => send(pending)} /> : !policy ? <Button small kind="ghost" title="동의 상태 다시 확인" disabled={busy} onPress={refresh} /> : null}
  </View>;
}
