// The reward server's 포인트 for a screen, read again each time the screen comes into view (S15P31E109-507 D9/D10).
// null = rewards off, not connected or not loaded: screens show only the 요리 점수 then.
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { cashAccountKey, fetchCashPoints } from "./appsvc";
import type { RewardsMe } from "./cashpoints";

export function useCashPoints(): RewardsMe | null {
  const [me, setMe] = useState<RewardsMe | null>(null);
  useFocusEffect(useCallback(() => {
    let on = true;
    // Clear a previous login before its personal balance can be displayed in a new session.
    setMe(null);
    cashAccountKey().then(async key => {
      if (!on) return;
      if (!key) { setMe(null); return; }
      const value = await fetchCashPoints();
      if (on && key === await cashAccountKey()) setMe(value);
    }).catch(() => { if (on) setMe(null); });
    return () => { on = false; };
  }, []));
  return me;
}
