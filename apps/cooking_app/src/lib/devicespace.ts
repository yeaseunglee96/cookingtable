// How much storage the phone has left (S15P31E109-909), for 설정 > 이 휴대폰에 저장된 데이터. A synchronous read of the phone's own number; the web has
// none (expo-file-system answers 0 there and prints a warning), so there it is null and the line is left out (lib/storageinfo.ts).
import { Paths } from "expo-file-system";
import { Platform } from "react-native";

export function freeSpace(): number | null {
  if (Platform.OS === "web") return null;
  try {
    const n = Paths.availableDiskSpace;
    return Number.isFinite(n) && n > 0 ? n : null;
  } catch { return null; }
}
