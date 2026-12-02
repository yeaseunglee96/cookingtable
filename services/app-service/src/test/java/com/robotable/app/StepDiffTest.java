package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.util.*;

import org.junit.jupiter.api.Test;

/** S15P31E109-565: the edits worked out from the draft and the saved steps (no database). */
class StepDiffTest {
    static Map<String, Object> st(String label, double a, double b) { return Map.of("label", label, "start_s", a, "end_s", b); }
    static Map<String, Object> wrong(String label, double a, double b) { return Map.of("label", label, "start_s", a, "end_s", b, "wrong", true); }
    static String ops(List<Map<String, Object>> edits) { return edits.stream().map(Object::toString).reduce((x, y) -> x + " " + y).orElse(""); }

    final List<Map<String, Object>> draft = List.of(st("썰기", 0, 15), st("볶기", 15, 30), st("담기", 30, 40));

    @Test void nothingChangedIsEmpty() {
        assertEquals(List.of(), StepDiff.edits(draft, draft));
        assertEquals(List.of(), StepDiff.edits(draft, List.of(st("썰기", 0, 15.2), st("볶기", 15.2, 30), st("담기", 30, 40))), "within 0.25 s is the same");
    }

    @Test void aBoundaryMovedWithinTwoSeconds() {
        var e = StepDiff.edits(draft, List.of(st("썰기", 0, 13.5), st("볶기", 13.5, 30), st("담기", 30, 40)));
        assertEquals("{op=move, from_s=15.0, to_s=13.5}", ops(e));
    }

    @Test void aNewBoundaryIsASplitAndALostOneIsAMerge() {
        var split = StepDiff.edits(draft, List.of(st("썰기", 0, 15), st("볶기", 15, 22), st("볶기", 22, 30), st("담기", 30, 40)));
        assertEquals("{op=split, at_s=22.0}", ops(split));
        var merge = StepDiff.edits(draft, List.of(st("썰기", 0, 15), st("볶기", 15, 40)));
        assertEquals("{op=merge, at_s=30.0}", ops(merge));
    }

    @Test void aDifferentLabelOnMostlyTheSameTimeIsARename() {
        var e = StepDiff.edits(draft, List.of(st("양파 썰기", 0, 15), st("볶기", 15, 30), st("담기", 30, 40)));
        assertEquals("{op=rename, start_s=0.0, end_s=15.0, from=썰기, to=양파 썰기}", ops(e));
    }

    @Test void marksAndSeveralChangesTogether() {
        var e = StepDiff.edits(draft, List.of(st("썰기", 0, 13), st("볶기", 13, 20), wrong("간 맞추기", 20, 40)));
        // 13 is 2 s from 15 (moved); 20 has no draft partner (split); 30 lost its partner (merge). The last step overlaps
        // 볶기 and 담기 by 10 s each: the earlier draft step wins, and that is at least half of it, so it is a rename.
        assertEquals("{op=move, from_s=15.0, to_s=13.0} {op=split, at_s=20.0} {op=merge, at_s=30.0} "
            + "{op=rename, start_s=20.0, end_s=40.0, from=볶기, to=간 맞추기} {op=mark_wrong, start_s=20.0, end_s=40.0, label=간 맞추기}", ops(e));
        assertEquals("{op=split, at_s=12.0} {op=merge, at_s=15.0}",
            ops(StepDiff.edits(List.of(st("a", 0, 15), st("b", 15, 30)), List.of(st("a", 0, 12), st("b", 12, 30)))), "3 s away is not the same boundary");
    }

    @Test void theClosestPairsAreMatchedFirst() {
        // draft cuts 10 and 11.5; one saved cut at 11.4 belongs to 11.5 (0.1 away), so 10 was merged away
        var d = List.of(st("a", 0, 10), st("b", 10, 11.5), st("c", 11.5, 20));
        assertEquals("{op=merge, at_s=10.0}", ops(StepDiff.edits(d, List.of(st("a", 0, 11.4), st("c", 11.4, 20)))));
    }
}
