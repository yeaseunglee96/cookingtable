// 리워드 신청 칸의 시간 비례 안내 (S15P31E109-839). 디자인 안 A·B·C 는 lib/timepoints.ts 의 TIME_POINTS_DESIGN.apply 로 고른다.
// RewardApply 가 쓰므로 View·Text 만 쓴다(그 시험이 react-native 를 좁게 흉내 낸다).
import { StyleSheet, Text, View } from "react-native";
import { C } from "../lib/theme";
import { TIME_POINTS_DESIGN, durationText, pointText, pointsFor, rateText, type DesignChoice } from "../lib/timepoints";

// ④ 리워드 신청 안내 (RewardApply 의 설명 문구 자리)
export function TimeApplyIntro({ perHour, dailyCap, monthlyCap, holdDays, variant = TIME_POINTS_DESIGN.apply }:
  { perHour: number; dailyCap: number; monthlyCap: number; holdDays: number; variant?: DesignChoice }) {
  const limits = `하루 ${dailyCap}편, 한 달 ${monthlyCap}편까지 낼 수 있어요.\n승인 뒤 ${holdDays}일이 지나면 확정돼요.`;
  if (variant === "B") {
    return (
      <View style={{ gap: 8 }}>
        <Text style={st.note}>심사를 통과한 영상은 길이만큼 포인트가 쌓여요.</Text>
        <View style={st.table}>
          {[600, 1800, 3600].map((sec) => (
            <View key={sec} style={st.tableRow}><Text style={st.note}>{durationText(sec)} 영상</Text><Text style={[st.note, st.strong]}>{pointText(pointsFor(sec, perHour))}</Text></View>
          ))}
        </View>
        <Text style={st.note}>{limits}</Text>
      </View>
    );
  }
  if (variant === "C") return <Text style={st.note}>심사를 통과한 영상은 길이만큼 포인트가 쌓여요(1시간에 {pointText(perHour)}).{"\n"}{limits}</Text>;
  return <Text style={st.note}>심사를 통과한 영상은 길이만큼 포인트가 쌓여요. {rateText(perHour)}예요.{"\n"}{limits}</Text>;
}

// ④-C: 기록마다 미리 계산한 포인트. 앱이 아는 길이로 셈하므로 "약"을 붙인다(최종값은 서버가 잰 길이)
export function TimeApplyEstimate({ seconds, perHour, variant = TIME_POINTS_DESIGN.apply }: { seconds: number; perHour: number; variant?: DesignChoice }) {
  if (variant !== "C" || !(seconds > 0)) return null;
  return <Text style={st.estimate}>{durationText(seconds)} 영상 · 약 {pointText(pointsFor(seconds, perHour))}</Text>;
}

const st = StyleSheet.create({
  strong: { fontWeight: "700", color: C.ink },
  note: { fontSize: 16, lineHeight: 23, color: C.ink2 },
  table: { borderTopWidth: 1, borderTopColor: C.line },
  tableRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.line },
  estimate: { fontSize: 17, fontWeight: "700", color: C.brandInk },
});
