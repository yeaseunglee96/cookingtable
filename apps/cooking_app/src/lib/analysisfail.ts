// What the person is told when the server's analysis of the original video failed (S15P31E109-906; team QA 11/17: an 8-minute video ended as
// "분석에 실패했어요" with nothing else). The request service answers a failed analysis with a code and whether it can be tried again; it does not
// say why (app-service's "video_too_long", "reading_has_no_steps" and the like become one `recipe_process_uncertain` there, only "not cooking"
// has its own code). So the reason is built from what the phone can know:
//   - the code, when it says something ("올린 영상이 만료됐어요", "서버가 영상을 읽지 못했어요");
//   - the video's length against the longest video the server says it has verified for the automatic split (GET /v1/capabilities,
//     recipe_steps_verified_max_duration_s): over it, the limit is the reason and it is said with the number;
//   - otherwise an honest "the server did not say why", with what to do next. Never a made-up cause.
// Pure (no React Native), so it is unit tested (tests/analysisview.test.ts).
import { span } from "./limits";

/** The longest video (seconds) whose processing time the team has measured; the status screen already says that a longer one may take longer
 *  than the finish time it shows. A failed video over it gets that as a possible cause (a hint, not a finding). */
export const MEASURED_PROCESS_S = 480;

export type FailContext = {
  /** the video's length in seconds (the analysis pointer keeps it) */
  durationS?: number;
  /** the longest video the server has verified for the automatic split; null/undefined = not known (the server is off, or was not asked) */
  maxS?: number | null;
};
/** `title` is one short sentence without ". " inside (the status screen splits "title. body" at the first ". ", see analysisview.stoppedLines) */
export type FailText = { title: string; body: string };

const tooLong = (maxS: number, durationS: number): FailText => ({
  title: "영상이 너무 길어요",
  body: `자동 단계 나누기는 ${span(maxS)} 이하만 받아요(이 영상 ${span(durationS)}). 짧게 잘라서 다시 올려 주세요`,
});

/** what to do next: the retry button exists only when the server allows a retry (view.retryable); otherwise the video has to be sent again */
export const retryHint = (retryable: boolean): string =>
  retryable ? "아래 '분석 다시 시도' 버튼을 눌러 보세요" : "같은 영상으로는 다시 시도할 수 없어요. 홈에서 영상을 다시 골라 올려 주세요";

export function failureText(error: { code?: string; retryable?: boolean } | null | undefined, ctx: FailContext = {}): FailText {
  const retryable = error?.retryable === true;
  const { durationS, maxS } = ctx;
  const over = typeof maxS === "number" && maxS > 0 && typeof durationS === "number" && durationS > maxS;
  switch (error?.code) {
    case "input_expired":
      return { title: "올린 영상의 보관 기간이 지났어요", body: "영상을 다시 올려 주세요" };
    case "input_integrity_error":
      return { title: "올린 영상이 서버에서 맞지 않았어요", body: "올리는 도중 데이터가 달라졌어요. 영상을 다시 올려 주세요" };
    case "media_probe_failed":
    case "media_decode_failed":
      return { title: "서버가 영상을 읽지 못했어요", body: "영상 파일이 깨졌거나 지원하지 않는 형식일 수 있어요. 휴대폰으로 찍은 다른 MP4 영상을 골라 주세요" };
    case "resource_limit":
      return over ? tooLong(maxS as number, durationS as number)
        : { title: "영상이 서버가 처리할 수 있는 한도를 넘었어요", body: "영상이 너무 길거나 클 수 있어요. 더 짧게 잘라서 다시 올려 주세요" };
    default: {
      if (over) return tooLong(maxS as number, durationS as number);
      const long = typeof durationS === "number" && durationS > MEASURED_PROCESS_S
        ? ` ${span(MEASURED_PROCESS_S)}이 넘는 영상은 처리 시간이 길어 실패할 수 있어요. 더 짧게 잘라 올려 보세요.` : "";
      return { title: "분석에 실패했어요", body: `서버가 영상을 끝까지 분석하지 못했어요. 자세한 이유는 서버가 알려 주지 않았어요.${long} ${retryHint(retryable)}` };
    }
  }
}
