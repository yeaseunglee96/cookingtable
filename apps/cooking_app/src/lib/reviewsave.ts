// 단계 확인(검수)을 마친 뒤 "내 요리"에 저장됐는지 사람이 헷갈리지 않게 (S15P31E109-938, QA 4회차 d6).
// 검수 완료(모두 맞아요 / 수정한 내용이 좋아요)는 확인 내용을 서버에 접수할 뿐, '내 요리' 기록을 만들지 않는다. 기록은 레시피 카드 화면의
// "내 요리에 저장하기"를 눌러야 생긴다. 그런데 검수 직후 화면은 "확인 내용이 서버에 접수됐어요"라고만 말했고, "마치기"는 저장 없이 홈으로 나갔다.
// 그래서 검수를 끝낸 사람은 저장까지 끝났다고 여기고 '내 요리'에서 그 요리를 찾지 못했다.
// 이제 검수 직후 아직 저장 전이라고 말하고, 버튼은 "레시피 카드 만들고 저장하기"가 되며, "마치기"는 묻지 않고 바로 저장한다(13:35 QA 뒤).
// React 없이 단위 테스트한다(tests/reviewsave.test.ts).

/** 이 초안이 이미 '내 요리'에 저장된 기록인가 (같은 id의 기록이 휴대폰 기록장에 있다) */
export function savedToMine(records: readonly { id: string }[], id: string): boolean {
  return records.some((r) => r.id === id);
}

/** 검수 완료 직후 화면에 쓰는 한 줄: 서버 접수 여부 + '내 요리' 저장 여부 */
export function acceptedNote(accepted: "sent" | "local", hasRead: boolean, saved: boolean): string {
  const sent = accepted === "sent" ? "확인 내용이 서버에 접수됐어요."
    : hasRead ? "확인 내용을 기기에 보관했어요. 서버 접수 여부를 확인하지 못했어요."
      : "확인 내용을 이 기기에만 보관했어요. 서버에는 전달되지 않았어요.";
  return saved ? sent : `${sent}\n아직 '내 요리'에는 저장되지 않았어요. '마치기'를 누르면 바로 저장되고, 아래 버튼으로 레시피 카드를 꾸미며 저장할 수도 있어요.`;
}

/** 검수 완료 뒤 큰 버튼의 이름 */
export function afterAcceptButton(saved: boolean): string {
  return saved ? "레시피 카드 보기" : "레시피 카드 만들고 저장하기";
}

/**
 * "마치기"를 누르면 묻지 않고 '내 요리'에 저장할까 (S15P31E109-938, QA 0.4.4 이예승 13:35 "큰 문제"): 전에는 저장 전이면 한 번 묻고 레시피 카드
 * 화면으로 보냈는데, 사람들은 마치기로 끝났다고 여겨 '내 요리'에 기록이 없고 홈에는 "단계 이어서 하기"가 남았다. 이제 견본이 아니면 그 자리에서
 * 레시피 카드 화면과 같은 방법(lib/savedraft.ts saveDraftToMine)으로 저장한다. 이미 저장된 기록이면 그 기록을 갱신한다. 견본은 저장하지 않는다.
 */
export function saveOnFinish(o: { sample?: boolean }): boolean {
  return !o.sample;
}

/** 마치기로 저장한 뒤 한 줄 */
export function finishSavedNote(kind: "saved" | "updated"): string {
  return kind === "saved" ? "'내 요리'에 저장했어요" : "'내 요리'의 기록을 고쳤어요";
}

/**
 * 영상 분석 상태 화면(app/analysis-status.tsx)에서 끝난 분석의 큰 버튼 (S15P31E109-964, 갤럭시 S22 0.4.11).
 * 단계 확인을 마치고 '내 요리'에 저장한 뒤 뒤로 가기로 이 화면에 돌아오면 "요리 단계 결과 확인"이 그대로 있었다. 누르면 서버가 처음 나눈 단계로 새 초안을
 * 만들어 "0/6 확인"으로 보였고, 다시 확인하지 않았다는 듯한 화면에서 또 저장하면 확인해 둔 단계를 덮어쓸 수 있었다.
 * 이미 '내 요리'에 있는 기록이면 이 화면이 그렇게 말하고 버튼은 저장된 레시피 카드를 연다(새 초안을 만들지 않는다). 아니면 전처럼 단계 확인으로 간다.
 * 버튼 이름은 검수 직후 화면(afterAcceptButton)과 같은 말이다.
 */
export function statusReady(saved: boolean): { title: string; button: string; opens: "card" | "steps" } {
  return saved
    ? { title: "내 요리에 저장했어요", button: afterAcceptButton(true), opens: "card" }
    : { title: "단계 나누기가 끝났어요", button: "요리 단계 결과 확인", opens: "steps" };
}

/**
 * 홈의 "작성 중인 단계" 카드 (S15P31E109-938, QA 0.4.4 이예승 쪽지): 영상 평가(단계 확인·별점)를 마친 뒤에도 "단계 이어서 확인하기"가 남아
 * 무엇을 하라는 건지 알 수 없었다. 이제 세 경우로 나눈다.
 * - 이미 '내 요리'에 있는 기록의 초안인데 더 할 일이 없다(같은 단계이거나, 검수까지 마쳤다): 카드를 그리지 않는다(null).
 * - 검수는 마쳤지만 '내 요리'에 저장 전: 남은 일은 저장뿐이라고 말하고, 버튼도 저장하러 가는 이름이다.
 * - 검수 중: 단계 확인을 이어서 한다.
 * `alreadySavedCopy`는 draftkeep.alreadySaved(같은 기록이 기록장에 있고 초안에 더 바뀐 것이 없다)의 값이다.
 */
export function homeDraftCard(o: { dish: string; confirmed: boolean; saved: boolean; alreadySavedCopy: boolean }): { line: string; note: string | null; button: string } | null {
  if (o.alreadySavedCopy || (o.saved && o.confirmed)) return null;
  const dish = o.dish.trim() || "오늘의 요리";
  if (o.confirmed) return {
    line: `${dish} 단계 확인과 평가는 마쳤어요.`,
    note: "아직 '내 요리'에 저장하지 않았어요. 레시피 카드를 만들어 저장하면 '내 요리' 탭에 보여요.",
    button: "레시피 카드 만들고 저장하기",
  };
  return {
    line: `${dish} 단계를 확인하던 중이에요. 다른 영상을 시작하면 이 내용이 바뀔 수 있어요.`,
    note: null,
    button: "단계 확인 이어서 하기",
  };
}
