// Where the login return link lands (S15P31E109-334). +native-intent keeps the link for the login screen that is still waiting
// underneath, so this screen only steps back to it. Opened on its own (the app was closed during login) it goes to 설정.
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { View } from "react-native";
import { s } from "../lib/theme";

export default function AuthReturn() {
  const router = useRouter();
  useEffect(() => { if (router.canGoBack()) router.back(); else router.replace("/login?next=%2Fsettings"); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return <View style={s.screen} />;
}
