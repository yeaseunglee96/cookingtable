// 홈의 숏폼 카드 (S15P31E109-885). A short that is being made (or has just ended) while the person is on another screen is shown at the top of
// home, right under the split / analysis cards (AnalysisCards.tsx): where the work is now, and a tap opens the short on the share screen.
// The run itself lives in lib/shortJobStore.ts, so this card is only a view of it.
// S15P31E109-906 (team QA 11/17): a short that is being made shows a plain bar under the two lines, filling from left to right (lib/shortJob
// shortProgress); the picture beside it only loops and says nothing about how far it is. There is nothing to refresh by hand: the card follows
// the store, which the run (and the put-back job after the app was closed) keeps up to date.
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { StageArt, type ArtKind } from "./StageArt";
import { Icon } from "./ui";
import { cardShown, shortElapsed, shortLine, shortPhase, shortProgress, type ShortPhase } from "../lib/shortJob";
import { useShortJob } from "../lib/shortJobStore";
import { useApp } from "../lib/state";
import { C, s } from "../lib/theme";

/** the picture of the part the short is on: photos while the scenes are taken, the upload, the server drawing the short */
const RUNNING_ART: Record<ShortPhase, ArtKind> = { prepare: "photos", pick: "photos", upload: "upload", render: "read" };

export function ShortJobCard() {
  const router = useRouter();
  const job = useShortJob();
  const { data } = useApp();
  const [, setNow] = useState(0);
  const running = !!job && !job.end;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);

  // a record this phone no longer has (deleted, or another account's) has no short to open
  if (!job || !cardShown(job, Date.now()) || !data.records.some((r) => r.id === job.recId)) return null;
  const line = shortLine(job);
  const sub = job.end ? line.sub : `${line.sub} · ${shortElapsed(Date.now() - job.startedAt)}`;
  const art: ArtKind = !job.end ? RUNNING_ART[shortPhase(job.detail)] : job.end.kind === "done" ? "done" : "check";
  const pct = job.end ? 0 : Math.round(100 * shortProgress(job.detail));
  return (
    <Pressable
      onPress={() => router.push({ pathname: "/share/[kind]", params: { kind: "video", id: job.recId, tone: job.tone } })}
      accessibilityRole="button" accessibilityLabel={`${line.title}, ${sub}${job.end ? "" : `, ${pct}퍼센트`}`}
      style={({ pressed }) => [s.card, st.card, pressed && s.pressed]}>
      <StageArt kind={art} size={60} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={st.title} numberOfLines={2}>{line.title}</Text>
        <Text style={st.sub}>{sub}</Text>
        {/* the card is one button for a screen reader, which reads the percent in its label: the bar is only the picture of it */}
        {!job.end ? <View style={st.track} importantForAccessibility="no-hide-descendants" accessibilityElementsHidden><View style={[st.fill, { width: `${pct}%` }]} /></View> : null}
      </View>
      <Icon name="chevron-forward" size={20} color={C.ink3} />
    </Pressable>
  );
}

const st = StyleSheet.create({
  card: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, minHeight: 84, borderWidth: 1, borderColor: C.brandSoft },
  title: { fontSize: 17, lineHeight: 23, fontWeight: "700", color: C.ink },
  sub: { fontSize: 15, color: C.ink2 },
  track: { height: 8, borderRadius: 4, backgroundColor: C.sunk, overflow: "hidden", marginTop: 6 },
  fill: { height: 8, borderRadius: 4, backgroundColor: C.brand },
});
