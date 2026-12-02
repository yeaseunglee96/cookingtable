package com.robotable.app;

import java.math.BigDecimal;

/**
 * 단계 끝(end_s)이 영상 길이를 넘어도 되는 여유를 한곳에서 정한다 (S15P31E109-841, QA 1-6).
 *
 * 1초 1장 판독에서 사진 한 장은 [t, t+1) 구간을 뜻하므로, 마지막 사진까지 가는 단계는 "마지막 초 + 1"에서 끝난다.
 * 그래서 120.0초 영상의 초안이 121초에서 끝날 수 있다. 새 판독은 등록할 때 기록의 영상 길이로 잘라 저장하지만
 * (AnalysisOriginalProcessor.steps), 이미 저장된 초안과 사람이 고친 단계는 아래 여유 안이면 받는다.
 * 기록장 저장(AppApi.checkSteps)·별점(RatingApi)·확인 완료(ReviewApi)·판독 초안 등록(ReadTrailApi)이 모두 이 값을 쓴다.
 * 기록에 묶인 확인 완료를 검사하는 DB 함수 review_completion_matches(V32)도 같은 1초를 쓴다.
 */
final class StepBounds {
    private StepBounds() {}

    /** 영상 끝 뒤로 허용하는 최대 초. */
    static final BigDecimal END_TOLERANCE_S = BigDecimal.ONE;

    /** 단계 끝이 넘으면 안 되는 시각: 영상 길이 + 여유. */
    static BigDecimal endLimit(BigDecimal duration) {
        return duration.add(END_TOLERANCE_S);
    }

    static double endLimit(double duration) {
        return duration + END_TOLERANCE_S.doubleValue();
    }
}
