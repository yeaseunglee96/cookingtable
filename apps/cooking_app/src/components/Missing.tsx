// Shown when a link points at something the app no longer has (S15P31E109-346): an old card link, a deleted record,
// or an address with no screen. Before, these pages were blank or showed the router's English developer page.
// toRecords (S15P31E109-557): a link to one of MY records that this device does not have (deleted, or made on another phone or
// browser) offers the 내 요리 (기록장 until S15P31E109-892) first instead of 둘러보기.
import { useRouter } from "expo-router";
import { Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Chef } from "./ui";
import { s } from "../lib/theme";

export function Missing({ title = "찾는 요리가 없어요", body = "지워졌거나 주소가 바뀌었을 수 있어요.", toRecords = false }: { title?: string; body?: string; toRecords?: boolean }) {
  const router = useRouter();
  return (
    <SafeAreaView style={s.screen}>
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 10, padding: 24 }}>
        <Chef mood="worried" size={130} ground />
        <Text style={[s.title, { textAlign: "center" }]}>{title}</Text>
        <Text style={[s.body, { textAlign: "center" }]}>{body}</Text>
        <View style={{ alignSelf: "stretch", gap: 10, marginTop: 12, maxWidth: 420, width: "100%", marginHorizontal: "auto" }}>
          {toRecords
            ? <Button title="내 요리로 가기" icon="book-outline" onPress={() => router.replace("/me")} />
            : <Button title="둘러보기로 가기" icon="compass-outline" onPress={() => router.replace("/explore")} />}
          <Button kind="ghost" title="홈으로" icon="home-outline" onPress={() => router.replace("/")} />
        </View>
      </View>
    </SafeAreaView>
  );
}
