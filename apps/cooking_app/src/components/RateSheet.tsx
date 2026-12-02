import { useEffect, useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { qualityInput } from "../lib/ratingcore";
import type { RatingInput } from "../lib/readtrail";
import { C, s } from "../lib/theme";
import { Sheet } from "./Sheet";
import { Button } from "./ui";

/** 별도 의견 작성 없이 두 품질만 선택한다. 두 품질 모두 저장해야 완료한다. 닫기는 취소이며 완료로 기록하지 않는다. */
export function RateSheet({ open, onDone, onCancel }: { open: boolean; steps?: readonly unknown[]; onCancel: () => void; onDone: (input?: RatingInput) => Promise<void> | void }) {
  const [segment, setSegment] = useState(0);
  const [label, setLabel] = useState(0);
  const [busy, setBusy] = useState(false);
  const working = useRef(false);
  const [error, setError] = useState("");
  useEffect(() => { if (open) { setSegment(0); setLabel(0); setError(""); } }, [open]);
  async function finish(input?: RatingInput) {
    if (working.current) return;
    working.current = true; setBusy(true); setError("");
    try { await onDone(input); } catch { setError("평가를 기기에 저장하지 못했어요. 다시 시도해 주세요."); }
    finally { working.current = false; setBusy(false); }
  }
  return <Sheet open={open} title="AI 결과는 어떠셨나요?" onClose={() => { if (!working.current) onCancel(); }}>
    <Text style={s.body}>이번 AI 결과를 평가해 주세요. 1점은 많이 아쉬움, 5점은 매우 좋음이에요. 두 항목을 모두 고른 뒤 평가를 저장해 주세요.</Text>
    {([{ title: "구간 품질", detail: "요리 단계의 시작과 끝이 잘 나뉘었나요?", value: segment, set: setSegment }, { title: "라벨링 품질", detail: "각 단계의 동작·재료 이름과 설명이 맞나요?", value: label, set: setLabel }]).map(item => <View key={item.title} style={{ gap: 8, marginTop: 16 }}>
      <Text style={s.h2}>{item.title}</Text><Text style={s.body}>{item.detail}</Text>
      <View accessibilityRole="radiogroup" accessibilityLabel={item.title} style={{ flexDirection: "row", gap: 8 }}>
        {[1, 2, 3, 4, 5].map(value => <Pressable key={value} accessibilityRole="radio" aria-checked={item.value === value} accessibilityLabel={`${item.title} ${value}점`} accessibilityState={{ checked: item.value === value, disabled: busy }} disabled={busy} onPress={() => item.set(value)} style={{ minWidth: 46, minHeight: 54, flex: 1, alignItems: "center", justifyContent: "center", borderWidth: 1, borderRadius: 12, borderColor: item.value === value ? C.brand : C.line, backgroundColor: item.value === value ? C.sunk : C.card }}>
          <Text style={[s.body, { color: item.value === value ? C.brand : C.ink }]}>{item.value >= value ? "★" : "☆"}</Text><Text style={s.body}>{value}</Text>
        </Pressable>)}
      </View>
    </View>)}
    {error ? <Text accessibilityRole="alert" style={s.body}>{error}</Text> : null}
    <Button title={busy ? "기기에 저장하는 중…" : "평가 저장"} disabled={busy || !segment || !label} onPress={() => { void finish(qualityInput(segment, label)); }} />
  </Sheet>;
}

