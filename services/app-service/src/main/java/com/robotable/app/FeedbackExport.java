package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/**
 * 관리자 대시보드 「유저 피드백」 화면이 읽는 요약 파일 (S15P31E109-536). Read only: it changes nothing in the database.
 * Run once and exit, like MetricsExport: java -jar app-service.jar --app.feedback-to=&lt;file, e.g. live/feedback.json&gt;
 * (a timer on the server runs it; the dashboard is static files and reads only this JSON).
 * <ul>
 *   <li>What counts as feedback today: (1) step edits — the latest step_revision of a record in which the person fixed
 *       or marked a step wrong; (2) ratings from the app modal (result_rating, V11). Shorts, card news and posts have no
 *       feedback input yet, so they are listed as not_collected instead of zero.</li>
 *   <li>Tables that a server does not have yet (V11 ratings, V12 readings, V13 export ledger are still in draft MRs) are
 *       reported as state "absent", never as zero: "none yet" and "not installed" are different things on the screen.</li>
 *   <li>No nickname or owner_id is written. The record's dish name, the person's comment and the address of a post
 *       they published are written, because the screen is for finding what went wrong in which result; the file must
 *       stay behind the admin password. Deleted accounts are left out.</li>
 * </ul>
 * Where it went wrong: a rating gives reason codes; an edit gives the steps marked wrong/edited, and, when the draft the
 * AI first showed is known (rating draft_steps or step_read_draft), what the person changed against it (PROBLEMS below).
 */
@Component
class FeedbackExport implements ApplicationRunner {
    static final int MAX_ITEMS = 300;
    static final double MOVED_S = 2.0;   // a boundary further than this from every draft boundary counts as moved
    private final JdbcTemplate db;
    private final ConfigurableApplicationContext ctx;
    private final JsonMapper json = JsonMapper.builder().build();

    @Value("${app.feedback-to:}")
    String feedbackTo;

    FeedbackExport(JdbcTemplate db, ConfigurableApplicationContext ctx) { this.db = db; this.ctx = ctx; }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (feedbackTo.isBlank()) return;
        int items = write(Path.of(feedbackTo), Instant.now());
        System.out.println("wrote feedback summary (" + items + " items) to " + feedbackTo);
        System.exit(org.springframework.boot.SpringApplication.exit(ctx, () -> 0));
    }

    /** written next to the target and moved over it, so the dashboard never reads half a file */
    int write(Path out, Instant now) throws Exception {
        Map<String, Object> doc = build(now);
        Path dir = out.toAbsolutePath().getParent();
        Files.createDirectories(dir);
        Path tmp = Files.createTempFile(dir, "feedback", ".tmp");
        Files.write(tmp, json.writerWithDefaultPrettyPrinter().writeValueAsBytes(doc));
        Files.move(tmp, out, StandardCopyOption.REPLACE_EXISTING);
        try { out.toFile().setReadable(true, false); } catch (SecurityException e) { /* the web server may still read it */ }
        return ((List<?>) doc.get("items")).size();
    }

    boolean has(String table) {
        return Boolean.TRUE.equals(db.queryForObject("SELECT to_regclass(?) IS NOT NULL", Boolean.class, "app_service." + table));
    }
    boolean hasColumn(String table, String column) {
        return db.queryForObject("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'app_service' AND table_name = ? AND column_name = ?",
            Integer.class, table, column) > 0;
    }
    static final String UTC = "to_char(%s AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')";
    static String utc(String column) { return String.format(UTC, column); }
    static final String TRAIN_NOW = "coalesce((SELECT c.train FROM app_service.consent_event c WHERE c.record_id = r.id ORDER BY c.seq DESC LIMIT 1), false)";
    static final String LIVE_USER = "JOIN app_service.app_user u ON u.id = r.user_id AND u.owner_id NOT LIKE 'deleted:%'";

    Map<String, Object> build(Instant now) throws Exception {
        boolean ratings = has("result_rating"), reads = has("step_read_draft"), ledger = has("export_batch"), posts = has("publish_post");
        boolean revRead = reads && hasColumn("step_revision", "read_id"), rateRead = ratings && hasColumn("result_rating", "read_id");
        String weekAgo = now.minus(7, ChronoUnit.DAYS).toString();

        // posts the person published from a record: the way from a piece of feedback to the result itself
        Map<String, List<Map<String, Object>>> postsOf = new LinkedHashMap<>();
        if (posts) for (var p : db.queryForList("SELECT r.id::text AS record_id, p.provider, p.target_url AS url, " + utc("p.created_at") + " AS at"
                + " FROM app_service.publish_post p JOIN app_service.record r ON r.user_id = p.user_id AND r.client_id = p.record_client_id " + LIVE_USER
                + " ORDER BY p.created_at DESC")) {
            String rec = (String) p.remove("record_id");
            postsOf.computeIfAbsent(rec, k -> new ArrayList<>()).add(p);
        }

        List<Map<String, Object>> items = new ArrayList<>();
        Map<String, int[]> problems = new TreeMap<>();     // "source|code" -> [count]
        Map<String, int[]> analyzers = new TreeMap<>();    // analyzer -> [records, fixed, ratings, bad]
        long records = db.queryForObject("SELECT count(*) FROM app_service.record r " + LIVE_USER, Long.class);
        long withSteps = 0, fixedRecords = 0, steps = 0, stepsWrong = 0, stepsEdited = 0, edits7 = 0;
        String lastEdit = null;

        // ---- step edits: the latest steps of every record; feedback when the person fixed something ----
        String draftCol = revRead ? ", (SELECT d.steps::text FROM app_service.step_revision x JOIN app_service.step_read_draft d ON d.read_id = x.read_id"
            + " WHERE x.record_id = r.id ORDER BY x.revision LIMIT 1) AS draft_steps" : ", NULL AS draft_steps";
        if (ratings) draftCol += ", (SELECT g.draft_steps::text FROM app_service.result_rating g WHERE g.record_id = r.id ORDER BY g.received_at LIMIT 1) AS rated_draft";
        for (var row : db.queryForList("SELECT r.id::text AS record_id, r.dish, r.duration_s, s.revision, s.analyzer, s.steps::text AS steps, s.fixed_count,"
                + " s.confirm_mode, " + utc("s.submitted_at") + " AS at, " + TRAIN_NOW + " AS train_now" + draftCol
                + " FROM app_service.record r " + LIVE_USER
                + " JOIN app_service.step_revision s ON s.record_id = r.id AND s.revision = (SELECT max(m.revision) FROM app_service.step_revision m WHERE m.record_id = r.id)"
                + " ORDER BY s.submitted_at DESC")) {
            withSteps++;
            List<Map<String, Object>> fin = stepList((String) row.get("steps"));
            String draftText = row.get("draft_steps") != null ? (String) row.get("draft_steps") : (String) row.get("rated_draft");
            List<Map<String, Object>> draft = draftText == null ? null : stepList(draftText);
            int wrong = 0, edited = 0;
            for (var s : fin) { if (truthy(s.get("wrong"))) wrong++; if (truthy(s.get("edited"))) edited++; }
            steps += fin.size(); stepsWrong += wrong; stepsEdited += edited;
            int[] a = analyzers.computeIfAbsent(String.valueOf(row.get("analyzer")), k -> new int[4]);
            a[0]++;
            boolean fixed = ((Number) row.get("fixed_count")).intValue() > 0;
            if (!fixed) continue;
            fixedRecords++; a[1]++;
            String at = (String) row.get("at");
            if (lastEdit == null) lastEdit = at;
            if (at.compareTo(weekAgo) >= 0) edits7++;
            List<String> codes = editProblems(draft, fin, wrong);
            for (String c : codes) problems.computeIfAbsent("edit|" + c, k -> new int[1])[0]++;
            if (items.size() >= MAX_ITEMS) continue;
            var it = new LinkedHashMap<String, Object>();
            it.put("id", "edit:" + row.get("record_id") + ":" + row.get("revision"));
            it.put("kind", "step_edit"); it.put("target", "steps"); it.put("at", at);
            it.put("record_id", row.get("record_id")); it.put("dish", row.get("dish")); it.put("duration_s", row.get("duration_s"));
            it.put("verdict", "bad"); it.put("problems", codes); it.put("comment", null);
            it.put("analyzer", row.get("analyzer")); it.put("model", null); it.put("prompt_version", null);
            it.put("confirm_mode", row.get("confirm_mode")); it.put("revision", row.get("revision"));
            it.put("draft_steps", draft); it.put("final_steps", fin);
            it.put("train_now", row.get("train_now")); it.put("posts", postsOf.getOrDefault((String) row.get("record_id"), List.of()));
            items.add(it);
        }

        // ---- ratings from the app modal (V11); absent until that migration is on this server ----
        long ratingTotal = 0, good = 0, bad = 0, ratings7 = 0, withRead = 0;
        String lastRating = null;
        if (ratings) for (var row : db.queryForList("SELECT g.id::text AS id, r.id::text AS record_id, r.dish, r.duration_s, g.score, g.scale,"
                + " array_to_string(g.reasons, ',') AS reasons, g.comment, " + utc("g.rated_at") + " AS at, g.rated_revision, g.draft_steps::text AS draft_steps,"
                + " g.analyzer, g.model, g.prompt_version, g.app_version, s.steps::text AS final_steps, " + TRAIN_NOW + " AS train_now"
                + (rateRead ? ", g.read_id::text AS read_id" : ", NULL AS read_id")
                + " FROM app_service.result_rating g JOIN app_service.record r ON r.id = g.record_id " + LIVE_USER
                + " LEFT JOIN app_service.step_revision s ON s.record_id = g.record_id AND s.revision = g.rated_revision WHERE g.score IS NOT NULL ORDER BY g.rated_at DESC")) {
            ratingTotal++;
            String verdict = verdict(((Number) row.get("score")).intValue(), ((Number) row.get("scale")).intValue());
            if (verdict.equals("good")) good++; else if (verdict.equals("bad")) bad++;
            String at = (String) row.get("at");
            if (lastRating == null) lastRating = at;
            if (at.compareTo(weekAgo) >= 0) ratings7++;
            if (row.get("read_id") != null) withRead++;
            List<String> codes = new ArrayList<>();
            for (String c : String.valueOf(row.get("reasons")).split(",")) if (!c.isBlank()) codes.add(c);
            for (String c : codes) problems.computeIfAbsent("rating|" + c, k -> new int[1])[0]++;
            int[] a = analyzers.computeIfAbsent(row.get("analyzer") == null ? "모름" : (String) row.get("analyzer"), k -> new int[4]);
            a[2]++; if (verdict.equals("bad")) a[3]++;
            var it = new LinkedHashMap<String, Object>();
            it.put("id", "rating:" + row.get("id"));
            it.put("kind", "rating"); it.put("target", "steps"); it.put("at", at);
            it.put("record_id", row.get("record_id")); it.put("dish", row.get("dish")); it.put("duration_s", row.get("duration_s"));
            it.put("verdict", verdict); it.put("problems", codes); it.put("comment", row.get("comment"));
            it.put("analyzer", row.get("analyzer")); it.put("model", row.get("model")); it.put("prompt_version", row.get("prompt_version"));
            it.put("confirm_mode", null); it.put("revision", row.get("rated_revision"));
            it.put("draft_steps", stepList((String) row.get("draft_steps")));
            it.put("final_steps", row.get("final_steps") == null ? null : stepList((String) row.get("final_steps")));
            it.put("train_now", row.get("train_now")); it.put("posts", postsOf.getOrDefault((String) row.get("record_id"), List.of()));
            items.add(it);
        }
        items.sort(Comparator.comparing((Map<String, Object> m) -> (String) m.get("at")).reversed());
        if (items.size() > MAX_ITEMS) items = new ArrayList<>(items.subList(0, MAX_ITEMS));

        var summary = new LinkedHashMap<String, Object>();
        summary.put("records", records); summary.put("records_with_steps", withSteps); summary.put("records_fixed", fixedRecords);
        summary.put("steps", steps); summary.put("steps_wrong", stepsWrong); summary.put("steps_edited", stepsEdited);
        summary.put("ratings", ratings ? ratingTotal : null); summary.put("ratings_good", ratings ? good : null); summary.put("ratings_bad", ratings ? bad : null);
        summary.put("edits_last_7d", edits7); summary.put("ratings_last_7d", ratings ? ratings7 : null);

        List<Map<String, Object>> byTarget = new ArrayList<>();
        byTarget.add(target("steps", "collected", fixedRecords + ratingTotal, fixedRecords + bad));
        for (String t : List.of("shorts", "cards", "post")) byTarget.add(target(t, "not_collected", null, null));

        List<Map<String, Object>> byProblem = new ArrayList<>();
        for (var e : problems.entrySet()) {
            String[] k = e.getKey().split("\\|", 2);
            var m = new LinkedHashMap<String, Object>();
            m.put("code", k[1]); m.put("source", k[0]); m.put("target", "steps"); m.put("count", e.getValue()[0]);
            byProblem.add(m);
        }
        byProblem.sort(Comparator.comparing((Map<String, Object> m) -> (Integer) m.get("count")).reversed());
        List<Map<String, Object>> byAnalyzer = new ArrayList<>();
        for (var e : analyzers.entrySet()) {
            var m = new LinkedHashMap<String, Object>();
            m.put("analyzer", e.getKey()); m.put("records", e.getValue()[0]); m.put("fixed", e.getValue()[1]);
            m.put("ratings", ratings ? e.getValue()[2] : null); m.put("ratings_bad", ratings ? e.getValue()[3] : null);
            byAnalyzer.add(m);
        }

        // ---- how far feedback has travelled toward improvement: saved -> consented -> handed out -> checked before training ----
        var hitl = new LinkedHashMap<String, Object>();
        hitl.put("edits", stage("ok", fixedRecords, lastEdit, null));
        hitl.put("ratings", ratings ? stage("ok", ratingTotal, lastRating, Map.of("with_read_id", withRead)) : stage("absent", null, null, null));
        if (reads) {
            var r = db.queryForMap("SELECT count(*) AS total, count(*) FILTER (WHERE state = 'ok') AS ok, " + utc("max(read_at)") + " AS last_at,"
                + " (SELECT count(*) FROM app_service.step_read_draft) AS drafts FROM app_service.step_read");
            hitl.put("reads", stage("ok", (Long) r.get("total"), (String) r.get("last_at"), Map.of("answered", r.get("ok"), "drafts", r.get("drafts"))));
        } else hitl.put("reads", stage("absent", null, null, null));
        hitl.put("consent", stage("ok", db.queryForObject("SELECT count(*) FROM app_service.record r " + LIVE_USER + " WHERE " + TRAIN_NOW, Long.class), null, null));
        if (ledger) {
            var b = db.queryForMap("SELECT count(*) AS total, coalesce(sum(item_count), 0) AS items, " + utc("max(exported_at)") + " AS last_at,"
                + " count(*) FILTER (WHERE kind = 'rating_export') AS rating_batches, count(*) FILTER (WHERE kind = 'candidate_csv') AS candidate_batches"
                + " FROM app_service.export_batch WHERE state = 'complete'");
            hitl.put("exports", stage("ok", (Long) b.get("total"), (String) b.get("last_at"),
                Map.of("items", b.get("items"), "rating_batches", b.get("rating_batches"), "candidate_batches", b.get("candidate_batches"))));
            var c = db.queryForMap("SELECT count(*) AS total, " + utc("max(checked_at)") + " AS last_at, coalesce(sum(allowed_count), 0) AS allowed,"
                + " coalesce(sum(excluded_count), 0) AS excluded FROM app_service.export_check");
            hitl.put("training_checks", stage("ok", (Long) c.get("total"), (String) c.get("last_at"), Map.of("allowed", c.get("allowed"), "excluded", c.get("excluded"))));
            hitl.put("action_needed", stage("ok", db.queryForObject("SELECT count(*) FROM app_service.export_action_needed", Long.class), null, null));
        } else {
            hitl.put("exports", stage("absent", null, null, null));
            hitl.put("training_checks", stage("absent", null, null, null));
            hitl.put("action_needed", stage("absent", null, null, null));
        }

        var doc = new LinkedHashMap<String, Object>();
        doc.put("version", 1);
        doc.put("generated_at", now.truncatedTo(ChronoUnit.SECONDS).toString());
        doc.put("label_trust", "user_feedback_not_reviewed_gt");   // none of this is human-reviewed ground truth
        doc.put("max_items", MAX_ITEMS);
        doc.put("summary", summary); doc.put("by_target", byTarget); doc.put("by_problem", byProblem); doc.put("by_analyzer", byAnalyzer);
        doc.put("hitl", hitl); doc.put("items", items);
        return doc;
    }

    static Map<String, Object> target(String id, String state, Long feedback, Long problems) {
        var m = new LinkedHashMap<String, Object>();
        m.put("target", id); m.put("state", state); m.put("feedback", feedback); m.put("with_problem", problems);
        return m;
    }
    static Map<String, Object> stage(String state, Long total, String lastAt, Map<String, Object> more) {
        var m = new LinkedHashMap<String, Object>();
        m.put("state", state); m.put("total", total); m.put("last_at", lastAt);
        if (more != null) m.putAll(more);
        return m;
    }
    static boolean truthy(Object v) { return Boolean.TRUE.equals(v); }
    static double num(Object v) { return v instanceof Number n ? n.doubleValue() : Double.NaN; }

    @SuppressWarnings("unchecked")
    List<Map<String, Object>> stepList(String text) throws Exception {
        return (List<Map<String, Object>>) (List<?>) json.readValue(text, List.class);
    }

    /** 2-point: 2 = good, 1 = bad. 3-point: the middle is "mid". 5 stars: 4-5 good, 1-2 bad. */
    static String verdict(int score, int scale) {
        if (scale == 2) return score == 2 ? "good" : "bad";
        if (scale == 3) return score == 3 ? "good" : score == 1 ? "bad" : "mid";
        return score >= 4 ? "good" : score <= 2 ? "bad" : "mid";
    }

    /**
     * PROBLEMS an edit shows. Always: marked_wrong when a step carries the "틀렸어요" mark. With the AI's first draft known,
     * what the person changed against it: more_steps (the AI missed or merged steps), fewer_steps (the AI split too much or
     * made one up), boundary_moved (a cut is more than MOVED_S from every draft cut), label_changed (same count, other name).
     * Without the draft only "edited" can be said: the app sent the result but not what it was before.
     */
    static List<String> editProblems(List<Map<String, Object>> draft, List<Map<String, Object>> fin, int wrong) {
        List<String> out = new ArrayList<>();
        if (wrong > 0) out.add("marked_wrong");
        if (draft == null) { out.add("edited"); return out; }
        if (fin.size() > draft.size()) out.add("more_steps");
        if (fin.size() < draft.size()) out.add("fewer_steps");
        boolean moved = false;
        for (int i = 0; i + 1 < fin.size() && !moved; i++) {     // inner cuts only: the last end is the end of the video
            double cut = num(fin.get(i).get("end_s")), best = Double.MAX_VALUE;
            for (int j = 0; j + 1 < draft.size(); j++) best = Math.min(best, Math.abs(cut - num(draft.get(j).get("end_s"))));
            if (best > MOVED_S) moved = true;
        }
        if (moved) out.add("boundary_moved");
        if (fin.size() == draft.size())
            for (int i = 0; i < fin.size(); i++)
                if (!String.valueOf(fin.get(i).get("label")).equals(String.valueOf(draft.get(i).get("label")))) { out.add("label_changed"); break; }
        if (out.isEmpty()) out.add("edited");
        return out;
    }
}
