// Timeline editor: one coloured block per step across the video length and a handle on every inner boundary.
// Dragging a handle moves that boundary (moveBoundary keeps 1 s on both sides, 0.5 s snap) and seeks the video there.
// Handles follow the trim handles of widely used video editors (CapCut, iOS Photos, YouTube clips) (진미리, S15P31E109-349):
// a thin white line with a small knob, so a short step stays visible under it, inside a 44 px wide invisible grab area
// (Apple HIG 44 pt / Material 48 dp touch targets). While dragging, the time floats above the handle and each 0.5 s snap
// gives a light tick on phones.
// `now` (S15P31E109-378, 진미리): the playing position — a playhead line moves across the track and the step being
// played turns brand orange, so it is always clear which part of the video is on screen.
// S15P31E109-743 (step review): `onSeek` is also called while a handle, an edge or a segment is dragged (each time it snaps to a
// new time), so the video follows the finger and shows the frame under it. `focus` says what can be dragged: left out = everything,
// null = nothing (the review list only looks), a step number = only that step's boundaries, edges and block (its fix view).
// `active` is the step shown in the strong colour (default: the one playing now), `caption` the line over the track while nothing
// is dragged.
// S15P31E109-760: `onPick` — a tap on a step's number or colour bar picks that step (the review list passes it; the screen sends the video
// to the step's start and selects it, the same as a tap on its row). A bar that can be dragged here (the fix view's own step) keeps its drag
// and takes no tap; a step that cannot be dragged is a button. The words say "시작·끝" and "사이" instead of 경계.
// S15P31E109-768: every step is at least MIN_STEP_PX wide. On a straight scale a 5 s step of a 4 minute video was 7 px: no room for its
// number and hard to tap (the review list's number and bar are the buttons). The bar is drawn with a TrackMap (lib/timelinelayout.ts:
// short steps widened, long ones give up the width in proportion) and every drag turns the finger back into a time with the same map,
// so the handles still land on the time they show. While a step is being fixed (focus is a step number) the map is kept across its
// edits, so a handle stays under the finger and nothing jumps; the bar is laid out again when the list comes back.
// S15P31E109-800: while a step is being fixed, `onTap` is told when another step's bar is tapped (a finger that stayed down less than half a second
// and moved less than 10 px: lib/stepjump.ts isTap), and the screen goes on to fix that step. The handles and the fixed step's own bar drag exactly
// as before. A step's bar takes only the tap: a finger that moves, or a page scroll that starts on it, is not a tap and does nothing. The 44 px grab
// area of a handle covers most of a narrow neighbour, so a tap on it, clear of the handle's own line and on the neighbour's side, counts as a tap on
// that neighbour (lib/stepjump.ts throughHandle); the handle itself still only moves the video to its time.
import * as Haptics from "expo-haptics";
import { useMemo, useRef, useState } from "react";
import { PanResponder, Platform, Pressable, StyleSheet, Text, View, type AccessibilityActionEvent } from "react-native";
import { edgeRoom, mmss, moveBoundary, moveSegment, moveEdge } from "../lib/domain";
import { isTap, throughHandle, travelled } from "../lib/stepjump";
import { boxOf, numberSize, timeToX, trackMap, xToTime } from "../lib/timelinelayout";
import { C, s } from "../lib/theme";
import type { Step } from "../lib/types";

const TONES = ["#f6c9c6", "#e58a84", "#f3dcda", "#d9a19c", "#fbe3e1", "#c96d66"];

// The line under the title while one step is being fixed. S15P31E109-883: the video's own start and end stay put, so the first and the last step
// cannot be dragged as a whole (moveSegment gives the same list back in both directions): the line says so instead of promising it.
function wholeHint(steps: Step[], i: number, duration: number): string {
  const cur = steps[i];
  if (cur && (moveSegment(steps, i, cur.start - 1e6, duration) !== steps || moveSegment(steps, i, cur.start + 1e6, duration) !== steps)) return "색 막대를 끌면 이 단계가 통째로 움직여요.";
  return steps.length > 1 ? "이 단계는 통째로 옮길 수 없어요. 손잡이를 끌어 옆 단계와의 경계를 옮겨요." : "이 단계는 영상 전체라 옮길 수 없어요. 단계를 나누면 경계를 옮길 수 있어요.";
}

type Props = {
  steps: Step[]; duration: number; onChange: (steps: Step[], kind: "boundary_move" | "segment_move") => void; onSeek: (t: number) => void;
  onCommit: (before: Step[], after: Step[], kind: "boundary_move" | "segment_move") => void; now?: number;
  focus?: number | null;   // what can be dragged: undefined = everything, null = nothing, a step number = only that step's own handles
  active?: number;         // the step in the strong colour; default: the step playing now
  caption?: string;        // the line over the track while nothing is dragged; default: the playing step, or a hint
  onPick?: (i: number) => void;   // a tap on a step's number or bar (only steps that cannot be dragged here)
  onTap?: (i: number) => void;    // S15P31E109-800: while a step is fixed, a tap on another step's bar (or on its side of a handle): go and fix that one
};

// The width the track had when it was last measured. The review list and the fix view each draw their own Timeline, so the one that appears on
// 수정할래요 (and the one that comes back on 완료) used to start at width 0 and draw a collapsed bar for a frame before its layout was known
// (S15P31E109-883, the blink on opening an edit). It now starts from the last width and onLayout corrects it by the few pixels the two cards differ.
let lastTrackWidth = 0;

export function Timeline({ steps, duration, onChange, onSeek, onCommit, now, focus, active, caption, onPick, onTap }: Props) {
  const [w, setW] = useState(lastTrackWidth);
  const [drag, setDrag] = useState<{ i: number; t: number } | null>(null);
  const [touched, setTouched] = useState<number | null>(null);   // the bar under a finger that may be about to tap it: shown a little paler
  // where each step is drawn (lib/timelinelayout.ts). It is laid out again when the width, the video, the number of steps or `focus`
  // changes, and, while nothing can be dragged (the review list), whenever the steps change. While a step is being fixed an edit only
  // moves times inside this map.
  const map = useMemo(() => trackMap(steps, duration, w), [w, duration, steps.length, focus, focus === null ? steps : 0]); // eslint-disable-line react-hooks/exhaustive-deps
  // the latest values for the gesture callbacks, which are created once per handle
  const live = useRef({ steps, w, duration, onChange, onSeek, onCommit, map, focus, onTap });
  live.current = { steps, w, duration, onChange, onSeek, onCommit, map, focus, onTap };
  const responders = useRef<Record<number, ReturnType<typeof PanResponder.create>>>({});

  function responder(i: number) {
    if (responders.current[i]) return responders.current[i];
    let x0 = 0;
    let before: Step[] = [], latest: Step[] = [];
    let scale = live.current.map;   // the map the drag began on: the finger is turned back into a time with it until the release
    let downAt = 0, downX = GRAB / 2, downPage = { x: 0, y: 0 };   // when the finger came down, where on the grab area, and where on the screen (S15P31E109-800)
    const r = PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false, // keep the gesture even inside a ScrollView
      onPanResponderGrant: (e) => {
        const { steps: st, map: m } = live.current;
        before = st; latest = st; scale = m;
        x0 = timeToX(m, st[i].start);
        downAt = Date.now(); downX = e.nativeEvent.locationX; downPage = { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY };
        setDrag({ i, t: st[i].start });
      },
      onPanResponderMove: (_, g) => {
        const { steps: st, w: width } = live.current;
        if (!width) return;
        const t = xToTime(scale, x0 + g.dx);
        const next = moveBoundary(st, i, t);
        if (next !== st) {
          latest = next; live.current.onChange(next, "boundary_move");
          live.current.onSeek(next[i].start);   // the video follows the handle, so the frame under it can be seen
          setDrag({ i, t: next[i].start });
          if (Platform.OS !== "web") Haptics.selectionAsync().catch(() => {});
        }
      },
      onPanResponderTerminate: () => { live.current.onCommit(before, latest, "boundary_move"); setDrag(null); },
      onPanResponderRelease: (e, g) => {
        const st = latest;
        live.current.onCommit(before, st, "boundary_move");
        live.current.onSeek(st[i].start);
        setDrag(null);
        // S15P31E109-800: a tap on this handle's grab area that is clear of the handle's line and lands on the step beside it: go and fix that step
        const { focus: f, onTap: tap } = live.current;
        const to = tap && typeof f === "number"
          ? throughHandle({ ...travelled(g, downPage, { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY }), ms: Date.now() - downAt, offset: downX - GRAB / 2, left: i - 1, right: i, focus: f })
          : null;
        if (to !== null) tap?.(to);
      },
    });
    responders.current[i] = r;
    return r;
  }

  // a bar that is not the step being fixed: it takes only a tap. It does not claim a move (a finger that moves is no tap) and lets go when something
  // else asks for the touch (the page scrolling), so scrolling over the timeline still works.
  const tapResponders = useRef<Record<number, ReturnType<typeof PanResponder.create>>>({});
  function tapResponder(i: number) {
    if (tapResponders.current[i]) return tapResponders.current[i];
    let downAt = 0, downPage = { x: 0, y: 0 };
    const r = PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => false,
      onPanResponderTerminationRequest: () => true,
      onPanResponderGrant: (e) => { downAt = Date.now(); downPage = { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY }; setTouched(i); },
      onPanResponderRelease: (e, g) => {
        setTouched(null);
        if (isTap({ ...travelled(g, downPage, { x: e.nativeEvent.pageX, y: e.nativeEvent.pageY }), ms: Date.now() - downAt })) live.current.onTap?.(i);
      },
      onPanResponderTerminate: () => setTouched(null),
    });
    tapResponders.current[i] = r;
    return r;
  }

  const segmentResponders = useRef<Record<number, ReturnType<typeof PanResponder.create>>>({});
  function segmentResponder(i: number) {
    if (segmentResponders.current[i]) return segmentResponders.current[i];
    let x0 = 0;
    let before: Step[] = [], latest: Step[] = [];
    let scale = live.current.map;
    const r = PanResponder.create({
      onMoveShouldSetPanResponder: (_, g) => Math.abs(g.dx) > 5,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: () => { before = live.current.steps; latest = before; scale = live.current.map; x0 = timeToX(scale, before[i].start); },
      onPanResponderMove: (_, g) => {
        const { steps: st, w: width, duration: d } = live.current;
        if (!width) return;
        const next = moveSegment(st, i, xToTime(scale, x0 + g.dx), d);
        if (next !== st) { latest = next; live.current.onChange(next, "segment_move"); live.current.onSeek(next[i].start); }
      },
      onPanResponderRelease: () => { live.current.onCommit(before, latest, "segment_move"); live.current.onSeek(latest[i].start); },
      onPanResponderTerminate: () => live.current.onCommit(before, latest, "segment_move"),
    });
    segmentResponders.current[i] = r;
    return r;
  }

  const edgeResponders = useRef<Record<string, ReturnType<typeof PanResponder.create>>>({});
  function edgeResponder(i: number, edge: "start" | "end") {
    const key = `${i}-${edge}`;
    if (edgeResponders.current[key]) return edgeResponders.current[key];
    let x0 = 0, before: Step[] = [], latest: Step[] = [];
    let scale = live.current.map;
    const r = PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: () => { before = live.current.steps; latest = before; scale = live.current.map; x0 = timeToX(scale, before[i][edge]); setDrag({ i: i + 1, t: before[i][edge] }); },
      onPanResponderMove: (_, g) => {
        const { w: width, duration: d } = live.current;
        if (!width) return;
        const next = moveEdge(before, i, edge, xToTime(scale, x0 + g.dx), d);
        latest = next;
        live.current.onChange(next, "boundary_move");
        live.current.onSeek(next[i][edge]);
        setDrag({ i: i + 1, t: next[i][edge] });
      },
      onPanResponderRelease: () => { live.current.onCommit(before, latest, "boundary_move"); live.current.onSeek(latest[i][edge]); setDrag(null); },
      onPanResponderTerminate: () => { live.current.onCommit(before, latest, "boundary_move"); setDrag(null); },
    });
    edgeResponders.current[key] = r;
    return r;
  }

  const x = (t: number) => timeToX(map, t);
  const cur = now === undefined ? -1 : steps.findIndex((p) => now >= p.start && now < p.end);
  const hot = active ?? cur;   // the step in the strong colour
  // whether any of the given steps may be dragged here (focus: undefined = all, null = none, a number = that step only)
  const can = (...of: number[]) => focus === undefined || (focus !== null && of.includes(focus));
  return (
    <View style={{ gap: 6 }}>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={{ fontSize: 14, fontWeight: "700", color: C.ink }}>타임라인</Text>
        <Text style={[s.small, { flexShrink: 1, textAlign: "right" }, !drag && caption === undefined && cur >= 0 && { color: C.brandInk, fontWeight: "600" }]}>{drag ? `${drag.i}·${drag.i + 1}단계 사이 ${mmss(drag.t)}` : caption ?? (cur >= 0 ? `지금 ${cur + 1}단계 · ${mmss(now!)}` : focus === null ? "" : "손잡이를 끌어 옮겨요")}</Text>
      </View>
      {focus === null ? null : <Text style={[s.small, { fontSize: 14, lineHeight: 20 }]}>{typeof focus === "number" ? wholeHint(steps, focus, duration) : "손잡이를 끌면 시작과 끝이 움직여요. 색 막대를 끌면 이 단계가 통째로 움직여요."}</Text>}
      <View style={st.track} onLayout={(e) => { lastTrackWidth = e.nativeEvent.layout.width; setW(lastTrackWidth); }}>
        {steps.map((x0, i) => {
          const box = boxOf(map, x0);
          const bw = Math.max(1, box.width);
          const look = [st.block, { left: box.left, width: bw, backgroundColor: i === hot ? C.brand : x0.wrong ? "#ffd166" : TONES[i % TONES.length] }];
          // the number is in every step (each is at least MIN_STEP_PX wide); a smaller size only when the bar has more steps than fit
          const size = numberSize(bw, i + 1);
          const num = size ? <Text style={[st.num, size === 9 && st.numTight, i === hot && { color: "#fff" }]}>{i + 1}</Text> : null;
          // a step that cannot be dragged here is a button: the number and the bar both pick it. At least MIN_STEP_PX wide and the 44 px of
          // the bar tall, plus 8 px above and below (never to the sides: the next step is there)
          if (!can(i) && onPick) {
            return (
              <Pressable key={i} onPress={() => onPick(i)} hitSlop={{ top: 8, bottom: 8 }} accessibilityRole="button" accessibilityLabel={`${i + 1}단계 ${x0.label} 보기`} accessibilityState={{ selected: i === active }} style={look}>{num}</Pressable>
            );
          }
          // S15P31E109-800: while a step is being fixed, another step's bar goes to that step when it is tapped (a screen reader can do the same with its
          // "activate" action). The bar of the step being fixed keeps its drag and takes no tap.
          const goes = !can(i) && !!onTap;
          return (
            <View key={i} {...(can(i) ? segmentResponder(i).panHandlers : goes ? tapResponder(i).panHandlers : {})}
              {...(can(i) ? { accessibilityLabel: `${i + 1}단계 통째로 옮기기` } : goes ? {
                accessible: true, accessibilityRole: "button" as const, accessibilityLabel: `${i + 1}단계 ${x0.label} 고치러 가기`,
                accessibilityHint: "지금 단계는 완료한 것처럼 저장하고 이 단계를 고쳐요", accessibilityActions: [{ name: "activate" as const }],
                onAccessibilityAction: (e: AccessibilityActionEvent) => { if (e.nativeEvent.actionName === "activate") live.current.onTap?.(i); },
              } : {})}
              style={goes && touched === i ? [look, st.touched] : look}>
              {num}
            </View>
          );
        })}
        {w ? steps.slice(1).map((x0, j) => {
          if (steps[j].end !== x0.start || !can(j, j + 1)) return null;   // a boundary that cannot be dragged here shows no handle
          const on = drag?.i === j + 1;
          return (
            <View key={`h${j + 1}`} {...responder(j + 1).panHandlers} style={[st.grab, { left: x(x0.start) - GRAB / 2 }, on && { zIndex: 2 }]}
              accessibilityRole="adjustable" accessibilityLabel={`${j + 1}단계와 ${j + 2}단계 사이 ${mmss(x0.start)}`}>
              {/* drawn only: the touch always lands on the grab area itself, so where on it (locationX) says how far from the line a tap was */}
              <View pointerEvents="none" style={[st.line, on && { backgroundColor: C.brand }]} />
              <View pointerEvents="none" style={[st.knob, on && st.knobOn]} />
            </View>
          );
        }) : null}
        {w ? steps.flatMap((step, i) => (["start", "end"] as const).map((edge) => {
          // S15P31E109-883: an edge gets its own handle only where there is a gap beside it to grow into (it closes the gap). The video's own start
          // and end have none: they are fixed, so the last step's end can no longer be dragged inward and leave the end of the video with no step.
          const isolated = edgeRoom(steps, i, edge, duration) > 0;
          if (!isolated || !can(i)) return null;
          return <View key={`edge-${i}-${edge}`} {...edgeResponder(i, edge).panHandlers} style={[st.grab, { left: x(step[edge]) - GRAB / 2 }]}
            accessibilityRole="adjustable" accessibilityLabel={`${i + 1}단계 ${edge === "start" ? "시작" : "끝"} ${mmss(step[edge])}`}><View style={st.line} /><View style={st.knob} /></View>;
        })) : null}
        {w && now !== undefined && !drag ? (
          <View pointerEvents="none" style={[st.head, { left: Math.min(Math.max(x(now) - 1, 0), w - 2) }]}><View style={st.headDot} /></View>
        ) : null}
        {drag && w ? (
          <View pointerEvents="none" style={[st.bubble, { left: Math.min(Math.max(x(drag.t) - 26, 0), w - 52) }]}>
            <Text style={st.bubbleText}>{mmss(drag.t)}</Text>
          </View>
        ) : null}
      </View>
      <View style={[s.row, { justifyContent: "space-between" }]}><Text style={s.small}>0:00</Text><Text style={s.small}>{mmss(duration)}</Text></View>
    </View>
  );
}

const GRAB = 44;   // invisible touch width around each boundary
const st = StyleSheet.create({
  track: { height: 44, borderRadius: 10, backgroundColor: C.sunk, overflow: "visible" },
  block: { position: "absolute", top: 0, bottom: 0, alignItems: "center", justifyContent: "center", borderRightWidth: 1, borderColor: "#fff" },
  touched: { opacity: 0.7 },
  num: { fontSize: 11, fontWeight: "700", color: "#5c2d2a" },
  numTight: { fontSize: 9 },
  grab: { position: "absolute", top: -8, width: GRAB, height: 60, alignItems: "center", justifyContent: "center" },
  line: { position: "absolute", top: 8, bottom: 8, width: 2, backgroundColor: "#fff" },
  knob: {
    width: 10, height: 26, borderRadius: 5, backgroundColor: "#fff", borderWidth: 1.5, borderColor: C.ink2,
    shadowColor: "#2b1d14", shadowOpacity: 0.18, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 2,
  },
  knobOn: { backgroundColor: C.brand, borderColor: C.brand, transform: [{ scale: 1.15 }] },
  bubble: { position: "absolute", top: -34, width: 52, height: 24, borderRadius: 8, backgroundColor: C.ink, alignItems: "center", justifyContent: "center" },
  bubbleText: { color: "#fff", fontSize: 12, fontWeight: "700" },
  head: { position: "absolute", top: -6, bottom: -6, width: 2, backgroundColor: C.ink, borderRadius: 1, alignItems: "center", zIndex: 3 },
  headDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.ink, marginTop: -4 },
});
