package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** S15P31E109-880: the whole-original path uses the app's "is this cooking at all?" rule (readsteps.ts, -467). */
class NotCookingRuleTest {
    static List<Map<String, Object>> rows(String... verbs) {
        var out = new ArrayList<Map<String, Object>>();
        for (String v : verbs) out.add(Map.of("verb", v));
        return out;
    }
    static String[] repeat(String v, int n) { var a = new String[n]; java.util.Arrays.fill(a, v); return a; }

    @Test void aBeachWalkIsNotCooking() {
        assertTrue(AnalysisOriginalProcessor.notCooking(rows(repeat("other", 37)), 37));
    }
    @Test void aKitchenWithHalfIdleFramesIsCooking() {
        var v = new ArrayList<String>();
        for (int i = 0; i < 20; i++) { v.add("idle"); v.add(i % 2 == 0 ? "stir" : "wash_tool"); }
        assertFalse(AnalysisOriginalProcessor.notCooking(rows(v.toArray(String[]::new)), 40));
    }
    @Test void tooFewSeenFramesNeverCallItNotCooking() {
        var v = new ArrayList<String>(List.of(repeat("unknown", 30)));
        v.addAll(List.of(repeat("other", 10)));
        assertFalse(AnalysisOriginalProcessor.notCooking(rows(v.toArray(String[]::new)), 40));
        assertFalse(AnalysisOriginalProcessor.notCooking(null, 40));
        assertFalse(AnalysisOriginalProcessor.notCooking(rows(), 0));
    }
    @Test void justUnderTheLineIsNotCooking() {
        var v = new ArrayList<String>(List.of(repeat("other", 91)));
        v.addAll(List.of(repeat("cut", 9)));
        assertTrue(AnalysisOriginalProcessor.notCooking(rows(v.toArray(String[]::new)), 100));
        v.add("cut"); v.remove("other");
        assertFalse(AnalysisOriginalProcessor.notCooking(rows(v.toArray(String[]::new)), 100));
    }
}
