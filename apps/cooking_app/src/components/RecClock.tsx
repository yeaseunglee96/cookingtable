// "녹화 중 0:12", the red dot and the time on the top bar of 따라 찍기 while the camera records (S15P31E109-760). S15P31E109-910: a component of its own, so that its
// clock (it looks at the time every half second) draws only this pill, not the whole cook screen with its video player.
import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { mmss } from "../lib/domain";

/** `since`: when the recording began (ms, Date.now()) */
export function RecClock({ since }: { since: number }) {
  const [sec, setSec] = useState(0);
  useEffect(() => {
    const look = () => setSec(Math.max(0, Math.floor((Date.now() - since) / 1000)));
    look();
    const t = setInterval(look, 500);
    return () => clearInterval(t);
  }, [since]);
  return (
    <View style={st.rec} accessible accessibilityLabel={`녹화 중 ${mmss(sec)}`}><View style={st.recDot} /><Text style={st.recText}>녹화 중 {mmss(sec)}</Text></View>
  );
}

const st = StyleSheet.create({
  rec: { flexDirection: "row", gap: 6, alignItems: "center", backgroundColor: "#5a1f1a", paddingHorizontal: 12, height: 30, borderRadius: 15 },
  recDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: "#ff5a4d" },
  recText: { color: "#fff", fontWeight: "700", fontSize: 13 },
});
