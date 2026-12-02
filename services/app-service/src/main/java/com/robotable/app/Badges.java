package com.robotable.app;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;
import java.util.function.Predicate;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Badges, with the same ids, points and rules as the app (apps/cooking_app/src/lib/rewards.ts), computed from the
 * user's records on the server so they survive a phone change. Each badge is a score_event with key "badge:<id>",
 * so it is given once; badge points count in /me but not in the weekly ranking (weekly_score view).
 */
@Component
class Badges {
    record Facts(int records, int bestStreak, int fixes) {}
    record Badge(String id, String title, int points, Predicate<Facts> test) {}

    static final List<Badge> ALL = List.of(
        new Badge("first", "첫 기록", 50, f -> f.records() >= 1),
        new Badge("five", "기록 5편", 100, f -> f.records() >= 5),
        new Badge("ten", "기록 10편", 200, f -> f.records() >= 10),
        new Badge("streak3", "3일 연속", 100, f -> f.bestStreak() >= 3),
        new Badge("streak7", "7일 연속", 300, f -> f.bestStreak() >= 7),
        new Badge("streak14", "14일 연속", 600, f -> f.bestStreak() >= 14),
        new Badge("fixer", "꼼꼼한 검수자", 150, f -> f.fixes() >= 10));

    private final JdbcTemplate db;
    Badges(JdbcTemplate db) { this.db = db; }

    // the longest run of consecutive recording days in the whole history (not only up to today)
    static int bestStreak(List<LocalDate> days) {
        int best = 0, run = 0;
        LocalDate prev = null;
        for (LocalDate d : days) {
            run = prev != null && prev.plusDays(1).equals(d) ? run + 1 : 1;
            best = Math.max(best, run);
            prev = d;
        }
        return best;
    }

    Facts facts(UUID user) {
        // S15P31E109-844: like the app's own badges, only the records the person has (with steps, not deleted)
        String shown = AppApi.hasSteps("r.id") + " AND " + AppApi.notDeleted("r");
        Integer records = db.queryForObject("SELECT count(*) FROM app_service.record r WHERE r.user_id = ? AND " + shown, Integer.class, user);
        List<LocalDate> days = db.queryForList("SELECT DISTINCT r.recorded_on FROM app_service.record r WHERE r.user_id = ? AND " + shown + " ORDER BY 1", LocalDate.class, user);
        // fixes in each record's latest step revision, like the app counting wrong/edited steps of saved records
        Integer fixes = db.queryForObject("""
            SELECT coalesce(sum(s.fixed_count), 0) FROM app_service.step_revision s
            JOIN app_service.record r ON r.id = s.record_id
            WHERE r.user_id = ? AND s.revision = (SELECT max(revision) FROM app_service.step_revision x WHERE x.record_id = s.record_id)""",
            Integer.class, user);
        return new Facts(records == null ? 0 : records, bestStreak(days), fixes == null ? 0 : fixes);
    }

    List<Badge> earned(UUID user) {
        Facts f = facts(user);
        return ALL.stream().filter(b -> b.test().test(f)).toList();
    }
}
