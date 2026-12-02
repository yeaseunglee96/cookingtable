// "단계 고치기": the fix view of one step on the result screen (S15P31E109-760, 제품 책임자: it read like a video editor's tools). Top to
// bottom: what this step is (a short card: its name and where it runs), the timeline to drag, right under it the scene on screen with
// 여기서 시작 · 여기서 나누기 · 여기서 끝 (S15P31E109-799), then the two things people change most (where the step starts and where it ends,
// each with its time and the −5 … +5 s buttons), the name with names to tap, and a folded "더 보기" with the rare ones (split in the middle, join,
// move the whole step, delete, wrong, back to the AI's split). The video above it follows every change to the frame that changed. Plain words:
// "시작"·"끝", not 구간 / 경계. Undo is in the header (되돌리기 · 다시 하기).
// S15P31E109-780 (제품 책임자): the start and end buttons used to sit under the name field, below the fold of a phone. The timeline and
// the two ends are now one block right after the short step card, so they are on the first screen with the video above them; the
// name comes after them. 완료 stays where it was: pinned above the scrolling part (app/result.tsx) and again at the end of the page.
// S15P31E109-799 (장효준·제품 책임자): (1) the person pauses the video where a step really starts or ends and says so with one tap: the strip
// "지금 장면 0:12.3" shows the time of the video and its three buttons make that time the start, the cut or the end; (2) six buttons per end
// (−5 −1 −0.5 / +0.5 +1 +5), drawn without the unit ("단위: 초" is beside the time) so six fit on a line at 360 px; (3) under the name, the AI's own
// name and a few cooking names to tap (lib/labelsuggest.ts).
// S15P31E109-800 (제품 책임자): 이전 단계 / 다음 단계 sit on top of the short step card, so another step can be fixed without going out to the list: the step on
// screen is finished the way 완료 finishes it and the fix view of the one before / after opens (app/result.tsx; lib/stepjump.ts). They are greyed out at the
// first and the last step. The name box is drawn again for every step (its key), so a keyboard that was open for one step's name closes with it.
// The edits themselves (journal, history, video) are in app/result.tsx; this file only draws them and calls back.
import { useMemo, useState, type ReactNode } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { canEdit, canSplitAt, moveSegment } from "../lib/domain";
import { STEP_NAME_MAX } from "../lib/inputlimits";
import { suggestNames, type FirstStep } from "../lib/labelsuggest";
import { neighbourStep } from "../lib/stepjump";
import { canNudge, canSetEdgeAt, clock, deleteNote, edgeTime, lengthText, NUDGES, nudgeShort, nudgeText, pinnedEdge, type Edge } from "../lib/stepreview";
import { C, s } from "../lib/theme";
import type { Step } from "../lib/types";
import { Button, Icon } from "./ui";

// one end of the step: its time, and the buttons that move it. They are small buttons on purpose: those are not held back by the
// double-tap guard, so several presses in a row all count. A button that cannot move the end (the video's own start cannot go
// earlier, a step keeps at least 1 s) is greyed out. The start and the end share one card (see StepEditor), so they take little height.
// Six buttons in 290 px: no unit on their faces (the screen reader still hears "−0.5초"), a little less padding, and a wider gap between the
// minus ones and the plus ones.
const FIRST_PLUS = NUDGES.find((d) => d > 0);
function EndRow({ steps, i, edge, duration, onNudge, busy }: { steps: Step[]; i: number; edge: Edge; duration: number; onNudge: (d: number) => void; busy: boolean }) {
  const start = edge === "start";
  // S15P31E109-883: the video's own start and end stay put (no step is left without a label), so the line says why every button is greyed out
  const pinned = pinnedEdge(steps, i, edge, duration);
  return (
    <View style={{ gap: 8 }}>
      <View style={[s.row, { justifyContent: "space-between", alignItems: "baseline" }]}>
        <Text style={st.endHead}>{start ? "시작" : "끝"}  <Text style={st.endTime}>{clock(edgeTime(steps, i, edge))}</Text></Text>
        <Text style={[s.small, { flexShrink: 1, textAlign: "right" }]}>{pinned ? (start ? "영상의 처음이라 고정이에요" : "영상의 끝이라 고정이에요") : "단위: 초"}</Text>
      </View>
      <View style={[s.row, { gap: 4 }]}>
        {NUDGES.map((d) => (
          <Button key={d} small kind="ghost" title={nudgeShort(d)} label={nudgeText(d)} disabled={busy || !canNudge(steps, i, edge, d, duration)} onPress={() => onNudge(d)}
            style={[{ flex: 1, paddingHorizontal: 2 }, d === FIRST_PLUS && { marginLeft: 6 }]}
            hint={`${start ? "시작" : "끝"}을 ${Math.abs(d)}초 ${d < 0 ? "앞으로" : "뒤로"} 옮겨요`} />
        ))}
      </View>
    </View>
  );
}

// 지금 장면: the time the video shows, and the three things that scene can be. A button is greyed out where it would do nothing or could not keep
// 1 s on both sides (lib/stepreview setEdgeAt, lib/domain splitAt), so the time next to them tells why. `t` is the last time the player reported;
// what a press uses is asked of the player at that moment (app/result.tsx).
function SceneBar({ steps, i, duration, t, busy, onHere, onCutHere }: { steps: Step[]; i: number; duration: number; t: number; busy: boolean; onHere: (edge: Edge) => void; onCutHere: () => void }) {
  const at = clock(t);
  return (
    <View style={[st.card, st.tight, { gap: 8 }]}>
      <View style={[s.row, { justifyContent: "space-between", alignItems: "baseline" }]}>
        <Text style={st.endHead}>지금 장면  <Text style={st.endTime} accessibilityLabel={`영상 ${at}`}>{at}</Text></Text>
        <Text style={[s.small, { flexShrink: 1, textAlign: "right" }]}>멈춘 곳에서 눌러요</Text>
      </View>
      <View style={[s.row, { gap: 6 }]}>
        <Button small kind="soft" title="여기서 시작" disabled={busy || !canSetEdgeAt(steps, i, "start", t, duration)} onPress={() => onHere("start")} style={st.here}
          hint={`지금 장면 ${at}을 이 단계의 시작으로 해요`} />
        <Button small kind="ghost" title="여기서 나누기" disabled={busy || !canSplitAt(steps, i, t)} onPress={onCutHere} style={st.here}
          hint={`이 단계를 지금 장면 ${at}에서 둘로 나눠요`} />
        <Button small kind="soft" title="여기서 끝" disabled={busy || !canSetEdgeAt(steps, i, "end", t, duration)} onPress={() => onHere("end")} style={st.here}
          hint={`지금 장면 ${at}을 이 단계의 끝으로 해요`} />
      </View>
    </View>
  );
}

// one name to tap: it fills the name box (the person can still edit it). The one that is the name now shows as chosen.
function NameChip({ name, on, disabled, onPress }: { name: string; on: boolean; disabled: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={name} accessibilityHint="누르면 이름 칸에 들어가요" accessibilityState={{ selected: on, disabled }}
      disabled={disabled} onPress={onPress} style={({ pressed }) => [st.chip, on && st.chipOn, disabled && { opacity: 0.35 }, pressed && s.pressed]}>
      <Text numberOfLines={1} style={[st.chipText, on && { color: C.brandInk }]}>{name}</Text>
    </Pressable>
  );
}

export type EditorProps = {
  steps: Step[]; i: number; duration: number;
  busy: boolean;                         // greyed out while the journal is recovered or in conflict (S15P31E109-883: a save in flight only holds the touches, see app/result.tsx)
  nameValue: string; onName: (v: string) => void; onNameBlur: () => void; onNameFocus: () => void;
  nameBack?: string;                     // the name the step had when this view opened, when it can be put back
  onNameBack: () => void;
  previewing: boolean; onPreview: () => void;
  timeline: ReactNode;                   // the draggable timeline (the screen owns its callbacks)
  playhead?: number;                     // where the video is now, in seconds; missing = there is no video, so there is no scene to point at
  onNudge: (edge: Edge, d: number) => void;
  onHere: (edge: Edge) => void;          // 여기서 시작 / 여기서 끝: the scene on screen becomes the start / the end
  onCutHere: () => void;                 // 여기서 나누기: the step is cut at the scene on screen
  firstSteps?: readonly FirstStep[];     // the AI's steps as first shown (draft.firstSteps): the AI's own name for this step is offered back
  onPickName: (name: string) => void;    // a suggested name was tapped
  onGo: (dir: -1 | 1) => void;          // 이전 단계 / 다음 단계: finish this step like 완료 and fix the one before / after (S15P31E109-800)
  onShift: (dir: -1 | 1) => void;
  onSplit: () => void; onMerge: () => void; onDelete: () => void; onWrong: () => void;
  canDelete: boolean;
  canReset: boolean; onReset: () => void;
};

export function StepEditor(p: EditorProps) {
  const { steps, i, duration, busy } = p;
  const x = steps[i];
  const [more, setMore] = useState(false);
  // the chips follow the saved name, not the letters being typed, so they stay put while someone types
  const sug = useMemo(() => (x ? suggestNames({ label: x.label, step: { start: x.start, end: x.end }, first: p.firstSteps }) : { names: [] as string[] }), [x?.label, x?.start, x?.end, p.firstSteps]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!x) return null;
  const before = neighbourStep(steps.length, i, -1), after = neighbourStep(steps.length, i, 1);
  return (
    <View style={{ gap: 10 }}>
      {/* what this step is: short (its times are in the start and end rows below), so the timeline and both ends fit on the first screen */}
      <View style={[st.card, st.tight, { gap: 2 }]}>
        {/* the way to the step before and after, without going out to the list (greyed out at the ends); two equal buttons, so they keep their words at 320 px */}
        <View style={[s.row, { gap: 8, marginBottom: 6 }]}>
          <Button small kind="ghost" icon="chevron-back" title="이전 단계" disabled={busy || before === null} onPress={() => p.onGo(-1)} style={{ flex: 1 }}
            hint={before === null ? "첫 단계예요" : `지금 단계는 완료한 것처럼 저장해요. 갈 단계: ${before + 1}단계 ${steps[before].label}`} />
          <Button small kind="ghost" icon="chevron-forward" iconEnd title="다음 단계" disabled={busy || after === null} onPress={() => p.onGo(1)} style={{ flex: 1 }}
            hint={after === null ? "마지막 단계예요" : `지금 단계는 완료한 것처럼 저장해요. 갈 단계: ${after + 1}단계 ${steps[after].label}`} />
        </View>
        <View style={[s.row, { justifyContent: "space-between", gap: 8 }]}>
          <Text style={s.small}>{i + 1}단계 고치기 · {lengthText(x.end - x.start)}</Text>
          <Button small kind="ghost" icon={p.previewing ? "pause" : "play"} title={p.previewing ? "멈추기" : "이 단계 다시 보기"} onPress={p.onPreview} />
        </View>
        <Text style={st.name} numberOfLines={2}>{x.label}</Text>
      </View>

      {/* drag the ends on the timeline ... */}
      {p.timeline}

      {/* ... or pause the video where the step starts or ends and say so: the scene on screen becomes the start, the cut or the end */}
      {p.playhead !== undefined ? <SceneBar steps={steps} i={i} duration={duration} t={p.playhead} busy={busy} onHere={p.onHere} onCutHere={p.onCutHere} /> : null}

      {/* ... or nudge them: the two things people change most, right under the timeline */}
      <View style={[st.card, st.tight, { gap: 10 }]}>
        <EndRow steps={steps} i={i} edge="start" duration={duration} onNudge={(d) => p.onNudge("start", d)} busy={busy} />
        <View style={st.rule} />
        <EndRow steps={steps} i={i} edge="end" duration={duration} onNudge={(d) => p.onNudge("end", d)} busy={busy} />
        <Text style={s.small}>−는 앞으로, +는 뒤로 옮겨요. 시작·끝은 0.5초 단위로 맞춰져요.</Text>
      </View>

      {/* the name */}
      <View style={st.card}>
        <Text style={st.endHead}>단계 이름</Text>
        <TextInput key={i} onFocus={p.onNameFocus} onBlur={p.onNameBlur} value={p.nameValue} onChangeText={p.onName} maxLength={STEP_NAME_MAX} style={st.nameInput} accessibilityLabel={`${i + 1}단계 이름`} />
        {sug.original !== undefined ? (
          <View style={{ gap: 6 }}>
            <Text style={s.small}>AI가 처음 붙인 이름</Text>
            <View style={st.chips}><NameChip name={sug.original} on={p.nameValue === sug.original} disabled={busy} onPress={() => p.onPickName(sug.original!)} /></View>
          </View>
        ) : null}
        {sug.names.length ? (
          <View style={{ gap: 6 }}>
            <Text style={s.small}>이런 이름은 어때요? 누르면 이름 칸에 들어가요.</Text>
            <View style={st.chips}>{sug.names.map((name) => <NameChip key={name} name={name} on={p.nameValue === name} disabled={busy} onPress={() => p.onPickName(name)} />)}</View>
          </View>
        ) : null}
        <Text style={s.small}>이름을 바꾸고 다른 곳을 누르면 바로 저장돼요.</Text>
        {p.nameBack !== undefined ? <Button small kind="ghost" title="이름만 되돌리기" onPress={p.onNameBack} style={{ alignSelf: "flex-start" }} /> : null}
      </View>

      {/* the rare ones, folded */}
      <View style={st.card}>
        <Pressable onPress={() => setMore(!more)} accessibilityRole="button" accessibilityState={{ expanded: more }} accessibilityLabel={more ? "더 보기 접기" : "더 보기"}
          style={({ pressed }) => [s.row, { minHeight: 44, justifyContent: "space-between" }, pressed && s.pressed]}>
          <Text style={st.endHead}>더 보기</Text>
          <Icon name={more ? "chevron-up" : "chevron-down"} size={20} color={C.ink2} />
        </Pressable>
        {more ? (
          <View style={{ gap: 12 }}>
            <Text style={s.small}>이 단계를 둘로 나누거나 옆 단계와 합칠 수 있어요.</Text>
            <View style={[s.row, { gap: 6 }]}>
              <Button small kind="ghost" title="가운데서 나누기" disabled={busy || !canEdit(steps, "split", i)} onPress={p.onSplit} style={{ flex: 1 }} />
              <Button small kind="ghost" title="다음 단계와 합치기" disabled={busy || !canEdit(steps, "merge", i)} onPress={p.onMerge} style={{ flex: 1 }} />
            </View>
            <Text style={s.small}>이 단계를 길이는 그대로 앞뒤로 옮겨요.</Text>
            <View style={[s.row, { gap: 6 }]}>
              <Button small kind="ghost" title="0.5초 앞당기기" disabled={busy || moveSegment(steps, i, x.start - 0.5, duration) === steps} onPress={() => p.onShift(-1)} style={{ flex: 1 }} />
              <Button small kind="ghost" title="0.5초 미루기" disabled={busy || moveSegment(steps, i, x.start + 0.5, duration) === steps} onPress={() => p.onShift(1)} style={{ flex: 1 }} />
            </View>
            <Button small kind="ghost" title={x.wrong ? "틀렸어요 표시 지우기" : "이 단계는 틀렸어요"} disabled={busy} onPress={p.onWrong} />
            <Button small kind="ghost" title="이 단계 삭제" icon="trash-outline" disabled={busy || !p.canDelete} onPress={p.onDelete} />
            <Text style={s.small}>{deleteNote(i)} 원본 영상은 그대로 남아요.</Text>
            {p.canReset ? <Button small kind="ghost" icon="refresh" title="AI가 나눈 처음 단계로 되돌리기" disabled={busy} onPress={p.onReset} /> : null}
          </View>
        ) : null}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  card: { backgroundColor: C.card, borderRadius: 18, borderWidth: 1, borderColor: C.line, padding: 16, gap: 10 },
  name: { fontSize: 24, lineHeight: 30, fontWeight: "700", color: C.ink, letterSpacing: -0.4 },
  tight: { paddingVertical: 12, paddingHorizontal: 14 },
  rule: { height: 1, backgroundColor: C.line },
  endHead: { fontSize: 16, fontWeight: "700", color: C.ink },
  endTime: { fontSize: 22, fontWeight: "700", color: C.ink },
  nameInput: { minHeight: 48, maxHeight: 72, borderRadius: 10, borderWidth: 1, borderColor: C.line, paddingHorizontal: 12, fontSize: 17, color: C.ink, backgroundColor: "#fff" },
  // the three buttons of the scene strip share the line: a little less padding than a small button so "여기서 나누기" fits at 360 px
  here: { flex: 1, paddingHorizontal: 4 },
  // names to tap, as many as fit on a line, then the next line. 40 px tall like the small buttons; white with a line, orange when it is the name now
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { minHeight: 40, paddingHorizontal: 14, borderRadius: 999, backgroundColor: C.card, borderWidth: 1, borderColor: C.line, justifyContent: "center", maxWidth: "100%" },
  chipOn: { backgroundColor: C.brandSoft, borderColor: C.brand },
  chipText: { fontSize: 15, lineHeight: 20, fontWeight: "700", color: C.ink2 },
});
