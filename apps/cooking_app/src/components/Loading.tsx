// 불러오는 중 (S15P31E109-888, QA 11/16: "화면이 바뀌는 게 느리고 멈춘 것 같다"). A screen that waits for the phone's records (useApp().ready) used to draw
// nothing at all (`return null`) until they were in, so a slow start, or a card opened from a link, looked like a frozen app. This is the one light
// spinner for that wait: a plain background, a spinner and one line, in the same cream as the screens.
import { ActivityIndicator, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { C, s } from "../lib/theme";

export function Loading({ label = "불러오는 중이에요" }: { label?: string }) {
  return (
    <SafeAreaView style={s.screen}>
      <View accessible accessibilityRole="progressbar" accessibilityLabel={label} style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 12 }}>
        <ActivityIndicator size="large" color={C.brand} />
        <Text style={s.small}>{label}</Text>
      </View>
    </SafeAreaView>
  );
}
