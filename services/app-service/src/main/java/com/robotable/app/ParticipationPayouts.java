package com.robotable.app;

import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-930 (장효준 결정 2026-11-17): 모집 영상 리워드 지급.
 * 대상은 모집 신청한 사람이 신청한 뒤 올린 기록 중 지우지 않았고 AI 단계(step_revision)가 있는 것이다. AI가 요리가 아니라고 본 영상은
 * 단계가 만들어지지 않으므로 대상에 들지 않는다. 지급 기록이 없으면 "queue"(지급 대기)다.
 * 단계가 없는 기록은 판독 기록으로 나눠 센다(S15P31E109-930 후속, 운영 11/17 "판독 중" 13편이 실제로는 실패·미시작이었다):
 * "not_cooking"(AI가 요리 영상이 아니라고 봄), "read_failed"(판독 실패·멈춤·시작 안 됨), "reading"(지금 판독 중).
 * 1편 amount 원, 1인 최대 maxPerPerson 편. 지급하면 바로 받을 수 있는 금액이고, 운영자가 직접 보낸 뒤 "sent"로 기록한다.
 */
@Component
class ParticipationPayouts {
    static final Set<String> STATES = Set.of("queue", "held", "rejected", "paid", "sent");
    private final JdbcTemplate db;
    private final ParticipationContactCrypto crypto;
    private final FeedApi feed;
    private final JsonMapper json = JsonMapper.builder().build();
    final String campaign;
    final int amount;
    final int maxPerPerson;
    /** 단계 없는 기록이 판독 결과도 실패 까닭도 없이 이만큼(분) 아무 움직임이 없으면 "read_failed"(멈춤·시작 안 됨)로 센다 */
    final int readingStaleMinutes;

    ParticipationPayouts(JdbcTemplate db, ParticipationContactCrypto crypto, FeedApi feed,
                         @Value("${app.participation.reward-campaign:ssafy-20261113-online}") String campaign,
                         @Value("${app.participation.reward-won:10000}") int amount,
                         @Value("${app.participation.reward-max:3}") int maxPerPerson,
                         @Value("${app.participation.reading-stale-minutes:180}") int readingStaleMinutes) {
        this.db = db; this.crypto = crypto; this.feed = feed; this.campaign = campaign; this.amount = amount; this.maxPerPerson = maxPerPerson;
        this.readingStaleMinutes = readingStaleMinutes;
    }

    /**
     * 신청한 사람의 기록(신청 뒤, 지우지 않음), 그 사람 안에서 올린 순서, 최신 단계, 지급 기록.
     * 단계가 없으면 판독 흔적도 함께 본다: 서버 원본 판독 시도(analysis_processing_attempt)의 실패 까닭, 판독 한 번(step_read)의 최신 상태,
     * 마지막 움직임(기록 생성·시도 시작·판독 시작 중 가장 늦은 때)이 readingStaleMinutes 분보다 오래됐는지(read_stale).
     */
    private static final String CANDIDATES = """
        WITH reg AS (
          SELECT DISTINCT ON (user_id) id AS registration_id, user_id, created_at AS reg_at, campaign_id
            FROM app_service.participation_registration WHERE campaign_id = ? ORDER BY user_id, created_at
        ), cand AS (
          SELECT r.id AS record_id, r.user_id, r.client_id, r.dish, r.duration_s, r.recorded_on, r.created_at, reg.registration_id, reg.campaign_id,
                 (SELECT sr.steps FROM app_service.step_revision sr WHERE sr.record_id = r.id ORDER BY sr.revision DESC LIMIT 1) AS steps,
                 att.failed_reason AS read_fail, rd.state AS read_state,
                 greatest(r.created_at, att.started_at, rd.read_at) < clock_timestamp() - make_interval(mins => ?) AS read_stale
            FROM app_service.record r JOIN reg ON reg.user_id = r.user_id
            JOIN app_service.app_user u ON u.id = r.user_id
            LEFT JOIN LATERAL (SELECT a.failed_reason, a.started_at FROM app_service.analysis_processing_attempt a
                                WHERE a.owner_id = u.owner_id AND a.record_client_id = r.client_id ORDER BY a.started_at DESC LIMIT 1) att ON true
            LEFT JOIN LATERAL (SELECT s.state, s.read_at FROM app_service.step_read s
                                WHERE s.user_id = r.user_id AND s.record_client_id = r.client_id ORDER BY s.read_at DESC LIMIT 1) rd ON true
           WHERE r.created_at >= reg.reg_at
             AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = r.user_id AND t.client_id = r.client_id)
        )
        SELECT c.*, p.state AS payout_state, p.amount_won, p.note, p.decided_by, p.decided_at, p.sent_by, p.sent_at,
               row_number() OVER (PARTITION BY c.user_id, (c.steps IS NOT NULL) ORDER BY c.created_at, c.record_id) AS nth
          FROM cand c LEFT JOIN app_service.participation_payout p ON p.record_id = c.record_id
        """;

    /** 대시보드 요약과 앱 칩이 쓰는 순서. reading·not_cooking·read_failed는 단계가 없어 지급할 수 없다(목록 없음) */
    static final List<String> SUMMARY = List.of("reading", "not_cooking", "read_failed", "queue", "held", "rejected", "paid", "sent");

    static String stateOf(Map<String, Object> row) {
        Object s = row.get("payout_state");
        // S15P31E109-938: a paid or sent video stays paid or sent even without steps. Deleting the account removes the steps but keeps the
        // video and its payment as evidence; without this it showed up as "read_failed" and the payment dropped out of the totals.
        if ("paid".equals(s) || "sent".equals(s)) return s.toString();
        if (row.get("steps") == null) return readState(row);
        return s == null ? "queue" : s.toString();
    }

    /** S15P31E109-938: what the dashboard calls someone who deleted their account (their nickname is "deleted-…" by then) */
    static final String WITHDRAWN = "탈퇴한 참여자";

    /**
     * 단계 없는 기록의 판독 상태. 서버 판독이 요리 영상 아니라고 끝냈으면 not_cooking, 다른 까닭으로 끝냈거나 판독 한 번이 답 없이(unread·empty)
     * 끝났으면 read_failed. 끝났다는 흔적이 없어도 마지막 움직임 뒤 오래 조용하면(서버 재시작으로 끊김, 올리기가 끝나지 않아 판독을 시작조차 못 함)
     * read_failed. 그 밖은 지금 판독 중(reading).
     */
    static String readState(Map<String, Object> row) {
        Object fail = row.get("read_fail");
        if ("not_cooking".equals(fail)) return "not_cooking";
        if (fail != null) return "read_failed";
        Object st = row.get("read_state");
        if ("unread".equals(st) || "empty".equals(st)) return "read_failed";
        return Boolean.TRUE.equals(row.get("read_stale")) ? "read_failed" : "reading";
    }

    private List<Map<String, Object>> candidates(UUID onlyUser) {
        String sql = CANDIDATES + (onlyUser == null ? "" : " WHERE c.user_id = ?") + " ORDER BY c.created_at, c.record_id";
        return onlyUser == null ? db.queryForList(sql, campaign, readingStaleMinutes) : db.queryForList(sql, campaign, readingStaleMinutes, onlyUser);
    }

    // ---------- 대시보드 ----------
    Map<String, Object> list(String state) throws Exception {
        String want = state == null || state.isBlank() ? "queue" : state;
        if (!STATES.contains(want)) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_state");
        List<Map<String, Object>> rows = candidates(null);
        Map<String, Integer> summary = new LinkedHashMap<>();
        for (String s : SUMMARY) summary.put(s, 0);
        Map<Object, Integer> paidBy = new HashMap<>();
        Set<Object> people = new java.util.HashSet<>();
        for (Map<String, Object> r : rows) {
            String s = stateOf(r);
            summary.merge(s, 1, Integer::sum);
            people.add(r.get("user_id"));
            if (s.equals("paid") || s.equals("sent")) paidBy.merge(r.get("user_id"), 1, Integer::sum);
        }
        // 신청 연락처: 사람마다 한 번만 푼다(2026-12-01 자정 삭제 뒤에는 null)
        Map<Object, ParticipationContactCrypto.Details> contacts = new HashMap<>();
        for (Map<String, Object> c : db.queryForList("""
                SELECT r.user_id, c.nonce, c.ciphertext FROM app_service.participation_registration r
                  JOIN app_service.participation_contact c ON c.registration_id = r.id WHERE r.campaign_id = ?""", campaign)) {
            try { contacts.putIfAbsent(c.get("user_id"), crypto.open(campaign, (byte[]) c.get("nonce"), (byte[]) c.get("ciphertext"))); }
            catch (RuntimeException e) { contacts.putIfAbsent(c.get("user_id"), null); }
        }
        Map<Object, String> nick = new HashMap<>();
        Set<Object> withdrawn = new java.util.HashSet<>();
        for (Map<String, Object> u : db.queryForList("SELECT u.id, u.nickname, u.owner_id LIKE 'deleted:%' AS withdrawn FROM app_service.app_user u WHERE u.id IN (SELECT user_id FROM app_service.participation_registration WHERE campaign_id = ?)", campaign)) {
            boolean gone = Boolean.TRUE.equals(u.get("withdrawn"));
            nick.put(u.get("id"), gone ? WITHDRAWN : (String) u.get("nickname"));
            if (gone) withdrawn.add(u.get("id"));
        }
        Map<Object, String> cards = new HashMap<>();
        for (Map<String, Object> f : db.queryForList("SELECT record_id, card_key FROM app_service.feed_item WHERE record_id IS NOT NULL AND media_state = 'ready'"))
            cards.put(f.get("record_id"), (String) f.get("card_key"));
        long exp = Instant.now().getEpochSecond() + 900;
        List<Map<String, Object>> items = new ArrayList<>();
        for (Map<String, Object> r : rows) {
            if (!want.equals(stateOf(r))) continue;
            Map<String, Object> m = new LinkedHashMap<>();
            Object uid = r.get("user_id");
            ParticipationContactCrypto.Details c = contacts.get(uid);
            m.put("record_id", r.get("record_id")); m.put("user_id", uid); m.put("registration_id", r.get("registration_id"));
            m.put("nickname", nick.get(uid)); m.put("name", c == null ? null : c.name()); m.put("phone", c == null ? null : c.phone());
            m.put("withdrawn", withdrawn.contains(uid));
            // S15P31E109-938: a withdrawn person whose name and phone are kept only until the money is sent (AppApi.purgeUserRows)
            // (the row is there even when it cannot be opened any more, e.g. after the key is erased on 2026-12-01)
            boolean untilSent = withdrawn.contains(uid) && contacts.containsKey(uid);
            m.put("contact_until_sent", untilSent);
            m.put("withdrawn_note", withdrawn.contains(uid) ? (untilSent ? WITHDRAWN + " · 보낸 뒤 연락처 삭제" : WITHDRAWN) : null);
            m.put("dish", r.get("dish")); m.put("duration_s", r.get("duration_s"));
            m.put("recorded_on", String.valueOf(r.get("recorded_on"))); m.put("created_at", String.valueOf(r.get("created_at")));
            m.put("steps", r.get("steps") == null ? List.of() : json.readTree(r.get("steps").toString()));
            m.put("nth", r.get("nth")); m.put("person_paid", paidBy.getOrDefault(uid, 0));
            String key = cards.get(r.get("record_id"));
            m.put("video_url", key == null ? null : feed.url(key, "mp4", exp));
            m.put("cover_url", key == null ? null : feed.url(key, "jpg", exp));
            m.put("state", want); m.put("amount_won", r.get("amount_won") == null ? amount : r.get("amount_won"));
            m.put("note", r.get("note")); m.put("decided_by", r.get("decided_by"));
            m.put("decided_at", r.get("decided_at") == null ? null : r.get("decided_at").toString());
            m.put("sent_by", r.get("sent_by")); m.put("sent_at", r.get("sent_at") == null ? null : r.get("sent_at").toString());
            items.add(m);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("campaign_id", campaign); out.put("amount_won", amount); out.put("max_per_person", maxPerPerson);
        Map<String, Object> sum = new LinkedHashMap<>(summary); sum.put("people", people.size());
        out.put("summary", sum); out.put("items", items);
        return out;
    }

    /** pay·hold·reject·reopen·sent. 같은 기록에 동시에 두 번 눌러도 한 번만 바뀌게 기록 행을 잠근다 */
    @Transactional
    Map<String, Object> decide(String actor, UUID recordId, String action, String note, String method) {
        if (db.queryForList("SELECT id FROM app_service.record WHERE id = ? FOR UPDATE", UUID.class, recordId).isEmpty())
            throw new Reward.Refusal(HttpStatus.NOT_FOUND, "not_eligible");
        List<Map<String, Object>> rows = db.queryForList(CANDIDATES + " WHERE c.record_id = ?", campaign, readingStaleMinutes, recordId);
        if (rows.isEmpty()) throw new Reward.Refusal(HttpStatus.NOT_FOUND, "not_eligible");
        Map<String, Object> r = rows.get(0);
        // S15P31E109-938: a paid video of someone who deleted their account has no steps any more; the operator can still record that the
        // money was sent, but nothing else (taking it back would leave a pseudonymised record with nothing to decide on)
        if (r.get("steps") == null && !("sent".equals(action) && "paid".equals(r.get("payout_state"))))
            throw new Reward.Refusal(HttpStatus.NOT_FOUND, "not_eligible");
        UUID user = (UUID) r.get("user_id");
        String from = stateOf(r);
        String clean = note == null || note.isBlank() ? null : note.strip();
        if (clean != null && clean.length() > 200) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "note_too_long");
        String to;
        switch (action) {
            case "pay" -> {
                if (!Set.of("queue", "held").contains(from)) throw new Reward.Refusal(HttpStatus.CONFLICT, "bad_state");
                // 1인 최대 maxPerPerson 편: 같은 사람의 지급 기록을 잠그고 센다
                db.queryForObject("SELECT id FROM app_service.app_user WHERE id = ? FOR UPDATE", UUID.class, user);
                int paid = db.queryForObject("SELECT count(*) FROM app_service.participation_payout WHERE user_id = ? AND campaign_id = ? AND state IN ('paid','sent')", Integer.class, user, campaign);
                if (paid >= maxPerPerson) throw new Reward.Refusal(HttpStatus.CONFLICT, "cap_reached");
                to = "paid";
            }
            case "hold" -> { if (!Set.of("queue", "rejected").contains(from)) throw new Reward.Refusal(HttpStatus.CONFLICT, "bad_state"); to = "held"; }
            case "reject" -> {
                if (!Set.of("queue", "held").contains(from)) throw new Reward.Refusal(HttpStatus.CONFLICT, "bad_state");
                if (clean == null) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "note_required");
                to = "rejected";
            }
            case "reopen" -> { if (!Set.of("held", "rejected", "paid").contains(from)) throw new Reward.Refusal(HttpStatus.CONFLICT, "bad_state"); to = "queue"; }
            case "sent" -> { if (!"paid".equals(from)) throw new Reward.Refusal(HttpStatus.CONFLICT, "bad_state"); to = "sent"; }
            default -> throw new Reward.Refusal(HttpStatus.NOT_FOUND, "unknown_action");
        }
        String how = method == null || method.isBlank() ? "naverpay" : method;
        if ("sent".equals(to) && !Set.of("naverpay", "bank", "other").contains(how)) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_method");
        if ("queue".equals(to)) db.update("DELETE FROM app_service.participation_payout WHERE record_id = ?", recordId);
        else if ("sent".equals(to)) db.update("UPDATE app_service.participation_payout SET state = 'sent', sent_by = ?, sent_at = clock_timestamp(), sent_method = ? WHERE record_id = ?", actor, how, recordId);
        else db.update("""
            INSERT INTO app_service.participation_payout(record_id, user_id, campaign_id, state, amount_won, note, decided_by)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT (record_id) DO UPDATE SET state = EXCLUDED.state, amount_won = EXCLUDED.amount_won, note = EXCLUDED.note,
              decided_by = EXCLUDED.decided_by, decided_at = clock_timestamp(), sent_by = NULL, sent_at = NULL, sent_method = NULL""",
            recordId, user, campaign, to, amount, clean, actor);
        db.update("INSERT INTO app_service.participation_payout_event(record_id, action, from_state, to_state, amount_won, note, actor) VALUES (?,?,?,?,?,?,?)",
            recordId, action, from, to, "paid".equals(to) ? amount : null, "sent".equals(to) ? how : clean, actor);
        // S15P31E109-938 (장효준 결정 2026-11-17): someone who deleted their account while a payment was still to be sent kept their name and
        // phone only for sending it (AppApi.purgeUserRows). Once nothing of that campaign is left to send, they go in this same transaction.
        if ("sent".equals(to)) forgetContactOfWithdrawn(user);
        return Map.of("record_id", recordId, "state", to);
    }

    /** 탈퇴한(가명) 사용자의 연락처 중, 그 모집에서 아직 보내지 않은 지급(paid)이 없는 것을 지운다. 탈퇴하지 않은 사람은 건드리지 않는다 */
    void forgetContactOfWithdrawn(UUID user) {
        db.update("""
            DELETE FROM app_service.participation_contact WHERE registration_id IN (
              SELECT g.id FROM app_service.participation_registration g JOIN app_service.app_user u ON u.id = g.user_id
               WHERE g.user_id = ? AND u.owner_id LIKE 'deleted:%'
                 AND NOT EXISTS (SELECT 1 FROM app_service.participation_payout p WHERE p.user_id = g.user_id AND p.campaign_id = g.campaign_id AND p.state = 'paid'))""", user);
    }

    /** a database time as an ISO 8601 instant ("…Z") */
    static String iso(Object t) {
        if (t instanceof java.sql.Timestamp ts) return ts.toInstant().toString();
        if (t instanceof java.time.OffsetDateTime o) return o.toInstant().toString();
        if (t instanceof java.time.Instant i) return i.toString();
        return t.toString();
    }

    // ---------- 앱 ----------
    Map<String, Object> mine(UUID user) {
        boolean enrolled = !db.queryForList("SELECT 1 FROM app_service.participation_registration WHERE user_id = ? AND campaign_id = ?", Integer.class, user, campaign).isEmpty();
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("enrolled", enrolled); out.put("amount_won", amount); out.put("max_per_person", maxPerPerson);
        List<Map<String, Object>> items = new ArrayList<>();
        int paidWon = 0, sentWon = 0, reviewing = 0, paid = 0, sent = 0;
        if (enrolled) for (Map<String, Object> r : candidates(user)) {
            String s = stateOf(r);
            int won = r.get("amount_won") == null ? amount : ((Number) r.get("amount_won")).intValue();
            switch (s) {
                case "paid" -> { paid++; paidWon += won; }
                case "sent" -> { sent++; sentWon += won; }
                case "queue", "held" -> reviewing++;
                default -> {}
            }
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("client_id", r.get("client_id")); m.put("state", s); m.put("amount_won", won);
            // S15P31E109-938: the dish name on the server, so the app's badge and notice can name a record this phone does not have
            // (a new phone, after a logout that emptied it); it used to say "요리" then
            m.put("dish", r.get("dish"));
            // ISO 8601 in UTC ("2026-11-17T03:12:00Z"): Timestamp.toString() gave "2026-11-17 03:12:00.0" in the server's zone, which a phone
            // cannot read reliably, so "방금" and the first-look notice could not tell how recent a payment was
            m.put("decided_at", r.get("decided_at") == null || !Set.of("paid", "sent").contains(s) ? null : iso(r.get("decided_at")));
            m.put("sent_at", r.get("sent_at") == null ? null : iso(r.get("sent_at")));
            items.add(m);
        }
        out.put("totals", Map.of("paid_won", paidWon, "sent_won", sentWon, "reviewing", reviewing, "paid", paid, "sent", sent));
        out.put("items", items);
        return out;
    }
}

/** 대시보드(Nginx Basic 인증 → 내부 키)의 지급 화면. 키·출처 검사는 모집 화면(DashboardParticipation)과 같다. */
@RestController
@RequestMapping("/internal/dashboard/v1/rewards")
class DashboardRewards {
    private final ParticipationPayouts payouts;
    private final DashboardParticipation gate;
    DashboardRewards(ParticipationPayouts payouts, DashboardParticipation gate) { this.payouts = payouts; this.gate = gate; }

    record DecideIn(String note, String method) {}

    @GetMapping
    ResponseEntity<Map<String, Object>> list(HttpServletRequest request, @RequestParam(required = false) String state) throws Exception {
        gate.verify(request, false);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(payouts.list(state));
    }

    @PostMapping("/{recordId}/{action}")
    ResponseEntity<Map<String, Object>> decide(HttpServletRequest request, @PathVariable UUID recordId, @PathVariable String action,
                                               @RequestBody(required = false) DecideIn in) {
        String actor = gate.verify(request, true);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
            .body(payouts.decide(actor, recordId, action, in == null ? null : in.note(), in == null ? null : in.method()));
    }

    @ExceptionHandler(Reward.Refusal.class)
    ResponseEntity<Map<String, String>> refused(Reward.Refusal e) {
        return ResponseEntity.status(e.status).cacheControl(CacheControl.noStore()).body(Map.of("error", e.code));
    }

    @ExceptionHandler(ResponseStatusException.class)
    ResponseEntity<Map<String, String>> denied(ResponseStatusException e) {
        return ResponseEntity.status(e.getStatusCode()).cacheControl(CacheControl.noStore()).body(Map.of("error", "dashboard_request_refused"));
    }
}

/** 앱: 내 모집 리워드 현황(로그인한 참여자). 모집 신청을 안 했으면 enrolled=false, 빈 목록 */
@RestController
@RequestMapping("/api/app/v1/participation")
class ParticipationRewardsApi {
    private final ParticipationPayouts payouts;
    private final JdbcTemplate db;
    ParticipationRewardsApi(ParticipationPayouts payouts, JdbcTemplate db) { this.payouts = payouts; this.db = db; }

    @GetMapping("/me/rewards")
    ResponseEntity<Map<String, Object>> mine(@Caller.Owner String owner) {
        List<UUID> ids = db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        if (ids.isEmpty()) throw new Reward.Refusal(HttpStatus.FORBIDDEN, "not_registered");
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(payouts.mine(ids.get(0)));
    }

    @ExceptionHandler(Reward.Refusal.class)
    ResponseEntity<Map<String, String>> refused(Reward.Refusal e) {
        return ResponseEntity.status(e.status).body(Map.of("error", e.code));
    }
}
