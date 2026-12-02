// 학습 동의 기본값 (S15P31E109-510 phone check, 진미리): asking per video, all off, left the team with almost no videos to
// learn from. The person now agrees once ("내 요리 영상을 단계 나누기 개선에 쓰기"), and every new record starts with that
// answer; each video can still be turned off one by one in 설정. Never on without that one explicit yes.
// null = not asked yet.
import AsyncStorage from "@react-native-async-storage/async-storage";

const KEY = "cooking-train-default";

export async function trainDefault(): Promise<boolean | null> {
  try {
    const v = await AsyncStorage.getItem(KEY);
    return v === "1" ? true : v === "0" ? false : null;
  } catch { return null; }
}

export async function setTrainDefault(on: boolean) {
  try { await AsyncStorage.setItem(KEY, on ? "1" : "0"); } catch { /* storage blocked */ }
}
