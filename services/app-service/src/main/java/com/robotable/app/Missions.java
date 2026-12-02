package com.robotable.app;

import java.time.DayOfWeek;
import java.time.LocalDate;
import java.util.List;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Weekly missions: three per week, rotated from the same pool and with the same rule as the app
 * (apps/cooking_app/src/lib/missions.ts), so the phone and the server agree on which missions a week has.
 * A week's rows are written to app_service.mission the first time someone asks for it; operators can edit them there.
 */
@Component
class Missions {
    record Def(String id, String title, String hint, String regex, int goal, int points) {}

    static final List<Def> POOL = List.of(
        new Def("stew", "찌개 주간", "김치찌개·된장찌개 등 찌개를 처음부터 끝까지 찍기", "찌개|전골", 1, 300),
        new Def("noodle", "면 요리", "라면·파스타·우동 등 면 요리 찍기", "면|파스타|우동|국수|스파게티", 1, 200),
        new Def("rice", "볶음밥 두 번", "볶음밥·필라프·리조또를 두 번 기록하기", "볶음밥|필라프|리조또", 2, 250),
        new Def("soup", "국물 요리", "국·탕·수프를 찍기", "국$|국 |탕|수프|스프", 1, 300),
        new Def("egg", "달걀 요리", "계란말이·스크램블 등 달걀 요리 찍기", "계란|달걀|오믈렛|스크램블", 1, 150),
        new Def("meat", "고기 볶음", "불고기·제육·닭고기 볶음 찍기", "불고기|제육|닭|고기", 1, 200),
        new Def("three", "이번 주 3번", "어떤 요리든 이번 주에 3번 기록하기", ".*", 3, 300));

    private final JdbcTemplate db;
    Missions(JdbcTemplate db) { this.db = db; }

    static LocalDate monday(LocalDate d) { return d.with(DayOfWeek.MONDAY); }

    // same as the app: week number = days since 1970-01-01 (UTC) of that Monday / 7, three pool items from week*3
    static List<Def> rotation(LocalDate monday) {
        long n = Math.floorDiv(monday.toEpochDay(), 7);
        return List.of(0, 1, 2).stream().map(k -> POOL.get((int) Math.floorMod(n * 3 + k, POOL.size()))).toList();
    }

    // the week's missions from the table, written from the rotation when the week is new
    List<Def> week(LocalDate anyDay) {
        LocalDate m = monday(anyDay);
        for (Def d : rotation(m))
            db.update("INSERT INTO app_service.mission(week_start,id,title,hint,dish_regex,goal,points) VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                m, d.id(), d.title(), d.hint(), d.regex(), d.goal(), d.points());
        return db.query("SELECT id,title,hint,dish_regex,goal,points FROM app_service.mission WHERE week_start = ? ORDER BY id",
            (r, i) -> new Def(r.getString(1), r.getString(2), r.getString(3), r.getString(4), r.getInt(5), r.getInt(6)), m);
    }

    // this week's records of the user whose dish matches the mission, capped at the goal
    int progress(java.util.UUID user, Def d, LocalDate anyDay) {
        LocalDate m = monday(anyDay);
        // S15P31E109-844: only records with steps that the person still has (a failed analysis leaves one with none)
        Integer n = db.queryForObject("SELECT count(*) FROM app_service.record r WHERE r.user_id = ? AND r.recorded_on >= ? AND r.recorded_on < ? AND r.dish ~ ? AND "
            + AppApi.hasSteps("r.id") + " AND " + AppApi.notDeleted("r"), Integer.class, user, m, m.plusDays(7), d.regex());
        return Math.min(d.goal(), n == null ? 0 : n);
    }

    // users with at least one matching record this week
    int participants(Def d, LocalDate anyDay) {
        LocalDate m = monday(anyDay);
        Integer n = db.queryForObject("SELECT count(DISTINCT r.user_id) FROM app_service.record r WHERE r.recorded_on >= ? AND r.recorded_on < ? AND r.dish ~ ? AND "
            + AppApi.hasSteps("r.id") + " AND " + AppApi.notDeleted("r"), Integer.class, m, m.plusDays(7), d.regex());
        return n == null ? 0 : n;
    }
}
