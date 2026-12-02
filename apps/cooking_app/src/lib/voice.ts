// 숏폼 목소리 고름을 이 기기에 기억한다 (S15P31E109-534): 목소리 켜기·끄기와 스타일별로 고른 목소리.
// 다음 숏폼에도 그대로 쓴다. 고르는 규칙과 목록은 shortvoice.ts (저장소 없이 시험할 수 있게 따로 둠).
import AsyncStorage from "@react-native-async-storage/async-storage";
import { DEFAULT_PREF, parsePref, type VoicePref } from "./shortvoice";

const KEY = "recipick-short-voice";

export async function loadVoice(): Promise<VoicePref> {
  try { return parsePref(await AsyncStorage.getItem(KEY)); } catch { return { ...DEFAULT_PREF, pick: {} }; }
}
export async function saveVoice(p: VoicePref) {
  try { await AsyncStorage.setItem(KEY, JSON.stringify(p)); } catch { /* storage blocked: the choice lasts this visit */ }
}
