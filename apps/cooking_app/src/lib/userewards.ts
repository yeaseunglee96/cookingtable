// 모집 리워드(S15P31E109-932)를 화면에 들어올 때마다 다시 묻는 훅. 홈·내 요리·포인트가 쓴다.
// 모집 참여자(enrolled:true)일 때만 값이 있고, 신청 안 함·로그인 없음·서버 꺼짐/없음(404·501)·오류는 모두 null이라 화면은 리워드 표시를 숨긴다.
// 새로 지급된 영상이 있으면 휴대폰 알림을 띄운다(rewardNotice.ts).
// S15P31E109-938 (vc5 QA 11/17): 대시보드에서 지급해도 앱 포인트는 홈으로 나갔다 와야 바뀌었다(화면에 들어올 때만 물었다). 이제 화면이 보이는 동안
// LIVE_MS마다, 그리고 앱이 배경에서 돌아올 때(AppState active) 다시 묻는다. 배경에 있는 동안은 묻지 않는다.
// S15P31E109-928: React Compiler는 useCallback을 본문이 실제로 읽는 값으로 기억한다. 여기 포커스 함수는 바깥 값(계기)을 읽지 않는다: 타이머와
// AppState 구독이 모두 포커스 함수 안에 있고 화면을 떠날 때 함께 정리되므로, 처음 한 번 만든 함수를 계속 써도 맞다(tests/compilerdeps928.test.ts).
// 요리 이름은 알림을 띄우는 순간의 기록을 ref로 읽는다(기록이 바뀔 때마다 다시 묻지 않게). 휴대폰에 없는 기록은 서버가 준 이름을 쓴다.
import { useFocusEffect } from "expo-router";
import { useCallback, useRef, useState } from "react";
import { AppState } from "react-native";
import { cashAccountKey, fetchParticipationRewards } from "./appsvc";
import { rewardDish, type ParticipationRewards } from "./participationrewards";
import { noticeNewPaid } from "./rewardNotice";
import { useApp } from "./state";

/** 화면이 보이는 동안 다시 묻는 간격 */
export const LIVE_MS = 30_000;

export function useParticipationRewards(): ParticipationRewards | null {
  const { data } = useApp();
  const records = useRef(data.records);
  records.current = data.records;
  const [value, setValue] = useState<ParticipationRewards | null>(null);
  useFocusEffect(useCallback(() => {
    let on = true;
    setValue(null);   // usecash.ts와 같이: 다른 계정으로 바뀌었을 때 앞 계정의 돈이 한순간도 보이지 않게
    let shownFor: string | null = null;   // the account whose answer is on screen
    // first = on coming into view. A later ask that gets no answer (a moment without network) keeps what is shown for the same account
    const ask = (first: boolean) => cashAccountKey().then(async (key) => {
      if (!on) return;
      if (!key) { shownFor = null; setValue(null); return; }
      const r = await fetchParticipationRewards();
      // 기다리는 사이 계정이 바뀌었으면 앞 계정의 돈을 보이지 않는다
      if (!on || key !== await cashAccountKey()) return;
      if (r || first || shownFor !== key) { setValue(r); shownFor = r ? key : null; }
      if (r?.enrolled) void noticeNewPaid(key, r, rewardDish(r, (id) => records.current.find((x) => x.id === id)?.dish));
    }).catch(() => { if (on && first) setValue(null); });
    void ask(true);
    const timer = setInterval(() => { if (AppState.currentState === "active") void ask(false); }, LIVE_MS);
    const sub = AppState.addEventListener("change", (state) => { if (state === "active") void ask(false); });
    return () => { on = false; clearInterval(timer); sub.remove(); };
  }, []));
  return value?.enrolled ? value : null;
}
