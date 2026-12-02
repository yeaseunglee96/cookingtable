// Where the Google / 네이버 연결 return link lands (S15P31E109-950). The in-app browser normally catches cooking-record://publish; when the system opens
// the app with it instead, this screen only steps back to the screen that started the connection (the post being written). Opened on its own (the app
// was closed meanwhile) it goes to 설정, where the connection state is shown.
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { View } from "react-native";
import { s } from "../lib/theme";

export default function PublishReturn() {
  const router = useRouter();
  useEffect(() => { if (router.canGoBack()) router.back(); else router.replace("/settings"); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <View style={s.screen} />;
}
