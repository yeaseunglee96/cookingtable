package com.robotable.app;

import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Admin export of collection metrics as weekly sums only (S15P31E109-293).
 * No nickname, owner_id, record id or dish is written: every row is a week (Monday, Asia/Seoul) or the total.
 * Upload spec pass rate needs request-service data and is not computed here.
 * S15P31E109-295 appends usage columns after the original ones (existing readers keep working): active users (recorded that
 * week), returning users (also recorded the week before), review candidates (latest consent train and confirmed steps, the
 * same rule as CandidateExport), weekly mission completions and the users who completed one. In the total row active_users and
 * mission_users are distinct users over all weeks, and returning_users is empty because it only means something per week.
 * Run once and exit: java -jar app-service.jar --app.metrics-to=<empty folder>
 */
@Component
class MetricsExport implements ApplicationRunner {
    static final String HEADER = "week_start,new_users,records,uploaded_records,uploaded_minutes,train_consented_records,steps_confirmed_records,steps_fixed_records"
        + ",active_users,returning_users,review_candidate_records,mission_completions,mission_users";
    private final JdbcTemplate db;
    private final ConfigurableApplicationContext ctx;

    @Value("${app.metrics-to:}")
    String metricsTo;

    MetricsExport(JdbcTemplate db, ConfigurableApplicationContext ctx) { this.db = db; this.ctx = ctx; }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (metricsTo.isBlank()) return;
        int weeks = export(Path.of(metricsTo));
        System.out.println("exported metrics for " + weeks + " weeks to " + metricsTo);
        System.exit(org.springframework.boot.SpringApplication.exit(ctx, () -> 0));
    }

    // counts per week; minutes kept as BigDecimal so the total is the exact sum of the weeks
    static final class Week {
        long users, records, uploaded, consented, confirmed, fixed, active, returning, candidates, missions, missionUsers;
        BigDecimal minutes = BigDecimal.ZERO;
        void add(Week w) {
            users += w.users; records += w.records; uploaded += w.uploaded; consented += w.consented;
            confirmed += w.confirmed; fixed += w.fixed; minutes = minutes.add(w.minutes);
            candidates += w.candidates; missions += w.missions;
        }
        String row(String label) {
            return String.join(",", label, String.valueOf(users), String.valueOf(records), String.valueOf(uploaded),
                minutes.setScale(1, RoundingMode.HALF_UP).toPlainString(), String.valueOf(consented), String.valueOf(confirmed), String.valueOf(fixed),
                String.valueOf(active), returning < 0 ? "" : String.valueOf(returning), String.valueOf(candidates), String.valueOf(missions), String.valueOf(missionUsers));
        }
    }

    int export(Path dir) throws IOException {
        Files.createDirectories(dir);
        try (var listing = Files.list(dir)) {
            if (listing.findAny().isPresent()) throw new IOException("metrics folder must be empty: " + dir);
        }
        Map<String, Week> weeks = new TreeMap<>();
        db.query("""
            SELECT date_trunc('week', created_at AT TIME ZONE 'Asia/Seoul')::date::text, count(*)
            FROM app_service.app_user GROUP BY 1""",
            (x) -> { weeks.computeIfAbsent(x.getString(1), k -> new Week()).users = x.getLong(2); });
        // a record counts in the week it was recorded; consent and steps use each record's latest state, like CandidateExport
        db.query("""
            WITH consent AS (SELECT DISTINCT ON (record_id) record_id, train FROM app_service.consent_event ORDER BY record_id, seq DESC),
                 latest AS (SELECT DISTINCT ON (record_id) record_id, fixed_count FROM app_service.step_revision ORDER BY record_id, revision DESC)
            SELECT date_trunc('week', r.recorded_on)::date::text, count(*),
                   count(r.request_id), coalesce(sum(r.duration_s) FILTER (WHERE r.request_id IS NOT NULL), 0) / 60,
                   count(*) FILTER (WHERE c.train), count(l.record_id), count(*) FILTER (WHERE l.fixed_count > 0),
                   count(DISTINCT r.user_id), count(*) FILTER (WHERE c.train AND l.record_id IS NOT NULL)
            FROM app_service.record r LEFT JOIN consent c ON c.record_id = r.id LEFT JOIN latest l ON l.record_id = r.id
            GROUP BY 1""",
            (x) -> {
                Week w = weeks.computeIfAbsent(x.getString(1), k -> new Week());
                w.records = x.getLong(2); w.uploaded = x.getLong(3); w.minutes = x.getBigDecimal(4);
                w.consented = x.getLong(5); w.confirmed = x.getLong(6); w.fixed = x.getLong(7);
                w.active = x.getLong(8); w.candidates = x.getLong(9);
            });
        // returning: users who recorded in this week and in the week right before it
        db.query("""
            WITH a AS (SELECT DISTINCT user_id, date_trunc('week', recorded_on)::date AS w FROM app_service.record)
            SELECT a.w::text, count(*) FROM a JOIN a p ON p.user_id = a.user_id AND p.w = a.w - 7 GROUP BY 1""",
            (x) -> { weeks.computeIfAbsent(x.getString(1), k -> new Week()).returning = x.getLong(2); });
        db.query("""
            SELECT date_trunc('week', occurred_on)::date::text, count(*), count(DISTINCT user_id)
            FROM app_service.score_event WHERE kind = 'mission' GROUP BY 1""",
            (x) -> { Week w = weeks.computeIfAbsent(x.getString(1), k -> new Week()); w.missions = x.getLong(2); w.missionUsers = x.getLong(3); });
        List<String> lines = new ArrayList<>(List.of(HEADER));
        Week total = new Week();
        weeks.forEach((k, w) -> { lines.add(w.row(k)); total.add(w); });
        total.active = db.queryForObject("SELECT count(DISTINCT user_id) FROM app_service.record", Long.class);
        total.missionUsers = db.queryForObject("SELECT count(DISTINCT user_id) FROM app_service.score_event WHERE kind = 'mission'", Long.class);
        total.returning = -1;
        lines.add(total.row("total"));
        Files.write(dir.resolve("metrics.csv"), (String.join("\n", lines) + "\n").getBytes(StandardCharsets.UTF_8));
        return weeks.size();
    }
}
