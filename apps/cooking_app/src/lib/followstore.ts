// The phone side of "따라 한 요리" (S15P31E109-891; the rules are in followrec.ts, which is unit tested). The card a recording followed is kept in
// the phone's own storage by record id from the moment its split starts until the record is saved (then it is Rec.followedFrom): the server's
// reading can end after the analyze screen is gone, and the draft is then made by the analysis status screen from the record id alone.
// Nothing here is ever sent to the team server. Every call is best effort: a storage that cannot be read or written means "nothing known",
// never an error on the way to a record.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { parseFollowedMap, putFollowed } from "./followrec";
import type { FollowedFrom } from "./types";

const MAP_KEY = "recipick-record-followed";

// a split starts: its record id and the card its recording followed are kept together. Only one split runs at a time in the whole app, so two of
// these never run together; the status screen only reads.
export async function bindFollowed(recordId: string, f: FollowedFrom | undefined): Promise<void> {
  if (!f) return;
  try { await AsyncStorage.setItem(MAP_KEY, JSON.stringify(putFollowed(parseFollowedMap(await AsyncStorage.getItem(MAP_KEY)), recordId, f))); } catch { /* nothing is kept */ }
}
// the card the record's recording followed, if one was kept (nothing for a gallery video, a sample or a restored record)
export async function followedOfRecord(recordId: string): Promise<FollowedFrom | undefined> {
  try { return parseFollowedMap(await AsyncStorage.getItem(MAP_KEY))[recordId]; } catch { return undefined; }
}
