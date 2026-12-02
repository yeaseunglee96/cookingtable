// The phone side of the place chosen on 촬영 준비 (S15P31E109-873; the rules are in capturespot.ts, which is unit tested).
// Two small things are kept in the phone's own storage, and nothing here is ever sent to the team server:
//  - the place the person chose last, so the next 촬영 준비 (and a camera screen that skips the tips) starts from it;
//  - the place a recording was made at, by record id, from the moment its split starts until the record is saved (then it is Rec.spot).
// Every call is best effort: a storage that cannot be read or written means "no place known", never an error on the way to saving a record.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { DEFAULT_SPOT, parseSpot, parseSpotMap, putSpot, type SpotKey } from "./capturespot";

const LAST_KEY = "recipick-capture-spot";
const MAP_KEY = "recipick-record-spots";

export async function lastSpot(): Promise<SpotKey> {
  try { return parseSpot(await AsyncStorage.getItem(LAST_KEY)) ?? DEFAULT_SPOT; } catch { return DEFAULT_SPOT; }
}
export async function rememberLastSpot(spot: SpotKey): Promise<void> {
  try { await AsyncStorage.setItem(LAST_KEY, spot); } catch { /* the choice is only a convenience */ }
}

// a split starts: its record id and the place it was filmed at are kept together. Only one split runs at a time in the whole app, so two of these
// never run together; saveRecord only reads.
export async function bindSpot(recordId: string, spot: SpotKey | undefined): Promise<void> {
  if (!spot) return;
  try { await AsyncStorage.setItem(MAP_KEY, JSON.stringify(putSpot(parseSpotMap(await AsyncStorage.getItem(MAP_KEY)), recordId, spot))); } catch { /* no place is kept */ }
}
// the record is saved: the place its recording was made at, if one was kept (nothing for a gallery video, a sample or a restored record)
export async function spotOfRecord(recordId: string): Promise<SpotKey | undefined> {
  try { return parseSpotMap(await AsyncStorage.getItem(MAP_KEY))[recordId]; } catch { return undefined; }
}
