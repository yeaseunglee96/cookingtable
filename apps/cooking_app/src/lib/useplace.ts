// My place in this week's ranking for the small lines (the 기록장 header, the recipe card), asked again each time the screen comes into view
// (S15P31E109-733). The rules are in ranking.ts: the server's rank when it comes, nothing rank-like when a signed-in phone cannot have it,
// the labelled examples only for a phone that is not connected to the team server.
import { useFocusEffect } from "expo-router";
import { useCallback, useRef, useState } from "react";
import { serverRanking, svcConfig } from "./appsvc";
import * as Auth from "./auth";
import { askPlace, samplePlace, weeklyCount, type Asked, type Place, type RankView } from "./ranking";
import type { Rec } from "./types";

/**
 * `on` false: nothing is asked (the card shows its line only right after a save). A change of `again` asks once more (the card passes what its save
 * to the server answered: the server's score has the new record only then). Until the answer is in, and when it cannot be had, there is no rank.
 */
export function useWeekPlace(records: Rec[], on = true, again?: unknown): Place & { view: RankView } {
  const [asked, setAsked] = useState<Asked | { view: "loading" }>({ view: "loading" });
  const count = records.length;   // a record saved or deleted changes my score: ask again
  // S15P31E109-928: the React Compiler remembers a useCallback by what its body reads, so the body reads what should ask again
  const askedFor = useRef<{ count: number; again: unknown }>({ count: -1, again: undefined });
  useFocusEffect(useCallback(() => {
    askedFor.current = { count, again };
    if (!on) return;
    let live = true;   // an answer to an earlier ask must not replace a later one, nor arrive after the screen is gone
    askPlace({ enabled: async () => (await svcConfig()).enabled, ranking: () => serverRanking(), hasLogin: Auth.hasLogin }).then((a) => { if (live) setAsked(a); });
    return () => { live = false; };
  }, [count, on, again]));   // eslint-disable-line react-hooks/exhaustive-deps
  if (asked.view === "server") return { view: "server", ...asked.place };
  if (asked.view === "sample") return { view: "sample", ...samplePlace(weeklyCount(records)) };
  return { view: asked.view, rank: null, gap: null };
}
