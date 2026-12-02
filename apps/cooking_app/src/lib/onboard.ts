// Whether the first-visit pages (app/welcome.tsx) were finished on this device. Storage failures count as finished,
// so a blocked browser storage never traps someone in the welcome pages.
import AsyncStorage from "@react-native-async-storage/async-storage";

const KEY = "recipick-onboarded";
export async function onboarded(): Promise<boolean> {
  try { return (await AsyncStorage.getItem(KEY)) === "1"; } catch { return true; }
}
export async function finishOnboarding() {
  try { await AsyncStorage.setItem(KEY, "1"); } catch { /* storage blocked */ }
}

// -412: the login is offered once, right after the first recipe card is saved (not on the first screens).
// Storage failures count as already offered, so a blocked storage never shows it on every save.
const LOGIN_KEY = "recipick-login-offered";
export async function loginOffered(): Promise<boolean> {
  try { return (await AsyncStorage.getItem(LOGIN_KEY)) === "1"; } catch { return true; }
}
export async function markLoginOffered() {
  try { await AsyncStorage.setItem(LOGIN_KEY, "1"); } catch { /* storage blocked */ }
}
