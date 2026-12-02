package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class ReviewComparisonTest {
    @Test void delimiterInsideLabelCannotMakeDifferentStepsEqual() {
        var a=List.of(Map.<String,Object>of("label","a\t0\t1\nb","start_s",1,"end_s",2));
        var b=List.of(Map.<String,Object>of("label","a","start_s",0,"end_s",1),Map.<String,Object>of("label","b","start_s",1,"end_s",2));
        assertEquals(ReadTrailApi.stepsSha(a),ReadTrailApi.stepsSha(b),"old delimiter representation collides");
        assertFalse(ReviewApi.sameSteps(a,b));
        assertTrue(ReviewApi.sameSteps(List.of(Map.of("label","x","start_s",0,"end_s",1)),List.of(Map.of("label","x","start_s",0.0,"end_s",1.0))));
    }
    @Test void oneSecondPastTheVideoIsTheSingleTolerance() {
        // S15P31E109-841: 1초 1장 판독의 마지막 단계는 영상 길이 + 1초에서 끝날 수 있다. 확인·별점·기록장이 같은 여유를 쓴다.
        for(double end:new double[]{10.75,11}) {
            var steps=List.of(Map.<String,Object>of("label","x","start_s",0,"end_s",end));
            assertDoesNotThrow(()->ReviewApi.checkReviewSteps(steps,new java.math.BigDecimal("10")));
            assertDoesNotThrow(()->RatingApi.checkDraft(steps,10));
        }
        var past=List.of(Map.<String,Object>of("label","x","start_s",0,"end_s",11.25));
        assertThrows(Exception.class,()->ReviewApi.checkReviewSteps(past,new java.math.BigDecimal("10")));
        assertThrows(Exception.class,()->RatingApi.checkDraft(past,10));
        assertEquals(0,java.math.BigDecimal.ONE.compareTo(StepBounds.END_TOLERANCE_S));
    }
}
