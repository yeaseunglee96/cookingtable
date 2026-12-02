package com.robotable.app;

import java.util.*;

/**
 * S15P31E109-565: what the person changed, worked out from the draft the AI first showed and the steps they saved.
 * The app does not send its edits (result_rating.edits is always []), so the rating export derives them here instead of
 * handing out an empty list that reads like "nothing was changed". The ops use the words of V12 edits where they fit.
 * <ul>
 *   <li>Boundaries are the starts of the second and later steps. A saved boundary within {@link #MOVED_S} of a draft one
 *       is the same boundary (moved when more than {@link #SAME_S} away); the closest pairs are matched first.</li>
 *   <li>A saved boundary with no draft partner is a split, a draft boundary with no saved partner is a merge.</li>
 *   <li>A saved step whose label differs from the draft step it overlaps most (at least half of it) is a rename.</li>
 *   <li>A saved step marked wrong is mark_wrong. Changes to the very first start or the last end are not reported.</li>
 * </ul>
 * This is an approximation for a pipeline to start from, so every exported row says the version of these rules.
 */
final class StepDiff {
    static final String VERSION = "diff-v1";
    static final double SAME_S = 0.25, MOVED_S = 2.0;

    private StepDiff() {}

    static double num(Object v) { return v instanceof Number n ? n.doubleValue() : Double.parseDouble(String.valueOf(v)); }
    static double round(double v) { return Math.round(v * 1000) / 1000.0; }
    static List<Map<String, Object>> byStart(List<Map<String, Object>> steps) {
        List<Map<String, Object>> s = new ArrayList<>(steps);
        s.sort(Comparator.comparingDouble(m -> num(m.get("start_s"))));
        return s;
    }
    static List<Double> cuts(List<Map<String, Object>> steps) {
        List<Double> c = new ArrayList<>();
        for (int i = 1; i < steps.size(); i++) c.add(num(steps.get(i).get("start_s")));
        return c;
    }

    static List<Map<String, Object>> edits(List<Map<String, Object>> draftIn, List<Map<String, Object>> savedIn) {
        List<Map<String, Object>> draft = byStart(draftIn), saved = byStart(savedIn), out = new ArrayList<>();
        List<Double> d = cuts(draft), s = cuts(saved);
        // boundaries: closest pairs first, each boundary used once
        List<double[]> pairs = new ArrayList<>();   // {distance, saved index, draft index}
        for (int i = 0; i < s.size(); i++) for (int j = 0; j < d.size(); j++) {
            double dist = Math.abs(s.get(i) - d.get(j));
            if (dist <= MOVED_S) pairs.add(new double[] {dist, i, j});
        }
        pairs.sort(Comparator.comparingDouble((double[] p) -> p[0]).thenComparingDouble(p -> p[1]).thenComparingDouble(p -> p[2]));
        Integer[] partner = new Integer[s.size()];
        boolean[] draftUsed = new boolean[d.size()];
        for (double[] p : pairs) {
            int i = (int) p[1], j = (int) p[2];
            if (partner[i] == null && !draftUsed[j]) { partner[i] = j; draftUsed[j] = true; }
        }
        for (int i = 0; i < s.size(); i++) {
            if (partner[i] == null) out.add(op("split", "at_s", round(s.get(i))));
            else if (Math.abs(s.get(i) - d.get(partner[i])) > SAME_S) {
                Map<String, Object> m = op("move", "from_s", round(d.get(partner[i]))); m.put("to_s", round(s.get(i))); out.add(m);
            }
        }
        for (int j = 0; j < d.size(); j++) if (!draftUsed[j]) out.add(op("merge", "at_s", round(d.get(j))));
        // labels and marks
        for (Map<String, Object> st : saved) {
            double a = num(st.get("start_s")), b = num(st.get("end_s"));
            Map<String, Object> best = null; double bestOverlap = 0;
            for (Map<String, Object> dr : draft) {
                double ov = Math.min(b, num(dr.get("end_s"))) - Math.max(a, num(dr.get("start_s")));
                if (ov > bestOverlap) { bestOverlap = ov; best = dr; }
            }
            String label = String.valueOf(st.get("label"));
            if (best != null && bestOverlap >= (b - a) / 2 && !label.equals(String.valueOf(best.get("label")))) {
                Map<String, Object> m = op("rename", "start_s", round(a)); m.put("end_s", round(b)); m.put("from", best.get("label")); m.put("to", label); out.add(m);
            }
            if (Boolean.TRUE.equals(st.get("wrong"))) {
                Map<String, Object> m = op("mark_wrong", "start_s", round(a)); m.put("end_s", round(b)); m.put("label", label); out.add(m);
            }
        }
        return out;
    }

    static Map<String, Object> op(String name, String key, Object value) {
        Map<String, Object> m = new LinkedHashMap<>(); m.put("op", name); m.put(key, value); return m;
    }
}
