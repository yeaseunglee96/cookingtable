package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class ReviewChangeTest {
    private static Map<String,Object> step(String label,int start,int end) { return Map.of("label",label,"start_s",start,"end_s",end); }
    private static void check(String kind,List<Map<String,Object>> before,List<Map<String,Object>> after) {
        ReviewApi.checkChangeKind(new ReviewApi.Change("change-0001",kind,before,after,null));
    }
    @Test void movesSegmentWithAdjacentEdges() {
        var original=List.of(step("가",0,10),step("나",10,20),step("다",20,30));
        assertDoesNotThrow(()->check("segment_move",original,List.of(step("가",0,12),step("나",12,22),step("다",22,30))));
        assertThrows(Exception.class,()->check("segment_move",original,List.of(step("가",1,12),step("나",12,22),step("다",22,30))));
        assertThrows(Exception.class,()->check("segment_move",original,List.of(step("가",0,12),step("바뀜",12,22),step("다",22,30))));
        assertThrows(Exception.class,()->check("segment_move",original,List.of(step("가",0,12),step("나",12,23),step("다",23,30))));
        var gap=List.of(step("가",0,8),step("나",10,20),step("다",22,30));
        assertDoesNotThrow(()->check("segment_move",gap,List.of(step("가",0,8),step("나",11,21),step("다",22,30))));
        assertThrows(Exception.class,()->check("segment_move",gap,List.of(step("가",0,9),step("나",11,21),step("다",22,30))));
    }
    @Test void validatesOperationAgainstSnapshots() {
        var original=List.of(step("썰기",0,10),step("볶기",10,20));
        assertDoesNotThrow(()->check("label_change",original,List.of(step("씻기",0,10),step("볶기",10,20))));
        assertDoesNotThrow(()->check("delete",original,List.of(step("볶기",10,20))));
        assertDoesNotThrow(()->check("boundary_move",original,List.of(step("썰기",0,8),step("볶기",8,20))));
        assertDoesNotThrow(()->check("segment_move",original,List.of(step("썰기",0,10),step("볶기",11,21))));
        assertDoesNotThrow(()->check("split",original,List.of(step("썰기",0,5),step("썰기",5,10),step("볶기",10,20))));
        assertDoesNotThrow(()->check("merge",List.of(step("썰기",0,5),step("볶기",5,10)),List.of(step("썰기",0,10))));
        assertThrows(Exception.class,()->check("delete",original,List.of(step("볶기",11,20))));
        assertThrows(Exception.class,()->check("label_change",original,List.of(step("씻기",0,9),step("볶기",10,20))));
        assertThrows(Exception.class,()->check("segment_move",original,List.of(step("썰기",0,9),step("볶기",10,20))));
        assertThrows(Exception.class,()->check("split",original,List.of(step("썰기",0,4),step("썰기",5,10),step("볶기",10,20))));
    }
    /** S15P31E109-905: 앱의 단계 삭제(domain.deleteSegment)는 삭제한 단계의 시간을 이웃에게 넘긴다. 앞 세 목록은 앱 시험(stepgap.test.ts)과 같다. */
    @Test void acceptsADeleteThatHandsTheTimeToANeighbour() {
        var original=List.of(step("a",0,10),step("b",10,20),step("c",20,30));
        assertDoesNotThrow(()->check("delete",original,List.of(step("a",0,20),step("c",20,30))));   // 가운데 단계: 앞 단계가 끝을 늘린다
        assertDoesNotThrow(()->check("delete",original,List.of(step("a",0,10),step("b",10,30))));   // 마지막 단계: 앞 단계가 영상 끝까지
        assertDoesNotThrow(()->check("delete",original,List.of(step("b",0,20),step("c",20,30))));   // 첫 단계: 다음 단계가 시작을 당긴다
        assertDoesNotThrow(()->check("delete",List.of(step("a",0,10),step("b",10,20)),List.of(step("b",0,20))));   // 두 단계 중 첫 단계
        assertDoesNotThrow(()->check("delete",List.of(step("a",0,10),step("b",10,20)),List.of(step("a",0,20))));   // 두 단계 중 마지막 단계
        // 이전 앱이 보내는 모양(이웃은 그대로, 시간이 빈다)도 계속 받는다
        assertDoesNotThrow(()->check("delete",original,List.of(step("a",0,10),step("c",20,30))));
        assertDoesNotThrow(()->check("delete",original,List.of(step("b",10,20),step("c",20,30))));
        assertDoesNotThrow(()->check("delete",original,List.of(step("a",0,10),step("b",10,20))));
        // 이미 빈 구간이 있던 목록: 삭제한 단계의 시간을 통째로 받으므로 그 앞의 빈 구간도 메워지고, 반대쪽의 빈 구간은 그대로 남는다
        var holes=List.of(step("a",0,10),step("b",15,30),step("c",33,40));
        assertDoesNotThrow(()->check("delete",holes,List.of(step("a",0,30),step("c",33,40))));
        assertDoesNotThrow(()->check("delete",holes,List.of(step("a",0,10),step("b",15,40))));
        assertDoesNotThrow(()->check("delete",holes,List.of(step("b",0,30),step("c",33,40))));
    }
    @Test void refusesADeleteThatDoesNotMatchTheSnapshots() {
        var original=List.of(step("a",0,10),step("b",10,20),step("c",20,30));
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,10),step("c",10,30))));   // 가운데 단계를 다음 단계가 이어받음: 앱이 만들지 않는 모양
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,15),step("c",20,30))));   // 시간을 절반만 받음
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,25),step("c",20,30))));   // 삭제한 단계보다 더 늘어남
        assertThrows(Exception.class,()->check("delete",original,List.of(step("x",0,20),step("c",20,30))));   // 이름이 바뀜
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",1,20),step("c",20,30))));   // 이어받은 단계의 시작이 움직임
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,20),step("c",21,30))));   // 다른 단계도 바뀜
        assertThrows(Exception.class,()->check("delete",original,List.of(step("b",5,20),step("c",20,30))));   // 첫 단계의 시작까지 당기지 않음
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,10),step("b",10,31))));   // 마지막 단계의 끝을 넘어 늘어남
        assertThrows(Exception.class,()->check("delete",original,List.of(step("a",0,20),step("b",20,30))));   // 어느 단계를 지운 결과도 아님(두 단계가 함께 움직임)
        assertThrows(Exception.class,()->check("delete",List.of(step("a",0,10)),List.of(step("a",0,10),step("b",10,20))));   // 줄지 않음
    }
}
