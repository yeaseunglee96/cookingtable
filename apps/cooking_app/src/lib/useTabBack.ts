// The Android back key for a tab screen (S15P31E109-891): lib/tabback.ts decides, this does it. 홈 leaves the app (BackHandler.exitApp:
// letting the key through would walk the tab history back to the tab the person visited before), 기록장 and 둘러보기 go to 홈. It listens only
// while the tab is the one in front (useBackHandler), so a screen pushed over the tabs keeps its own back. The web and iOS have no back key.
import { useRouter } from "expo-router";
import { BackHandler } from "react-native";
import { tabBack, type BackTab } from "./tabback";
import { useBackHandler } from "./useBackHandler";

export function useTabBack(tab: BackTab) {
  const router = useRouter();
  useBackHandler(() => {
    if (tabBack(tab) === "exit-app") BackHandler.exitApp();
    else router.navigate("/");
    return true;
  });
}
