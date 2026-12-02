package com.robotable.app;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 둘러보기 서버 피드 (S15P31E109-912, 설계 design_proposals/explore-server-feed-design-20261117.md 4절).
 * <ul>
 *   <li>{@code GET /feed/videos?limit&cursor&sort&q}: 로그인한 가입자만(없으면 401, 미가입 403 {@code not_registered}). 다른 참여자의 AI로 나눈
 *       요리 영상(360p 사본이 준비된 것)과 팀 영상 9편을 keyset 커서로 나눠 준다. 총수는 세지 않는다.</li>
 *   <li>{@code GET /feed/media/{key}.mp4|.jpg?exp&sig}: 로그인 없이 서명·만료·현재 공개 상태만 본다(웹 {@code <video>}·{@code <img>}는
 *       Authorization 머리말을 보낼 수 없다). Range 요청은 206으로 답한다.</li>
 *   <li>{@code PUT/GET /records/{clientId}/feed}: 본인 숨김(opt-out). 기본은 보임(D1, 모집 참여 동의).</li>
 *   <li>{@code GET /admin/feed}, {@code POST /admin/feed/{key}/hide|unhide}: 관리자(Caller.Admin) 숨김.</li>
 * </ul>
 * 보이는 조건은 {@link #VISIBLE} 한 곳에 있다. 기록 삭제(record_tombstone)·계정 삭제(app_user 행 없음, 'deleted:' 가명, owner_tombstone)는
 * 정리 작업({@link FeedMediaWorker})을 기다리지 않고 다음 요청부터 빠진다.
 */
@RestController
@RequestMapping("/api/app/v1")
class FeedApi {
    private static final Logger log = LoggerFactory.getLogger(FeedApi.class);
    static final int DEFAULT_LIMIT = 20, MAX_LIMIT = 50, MAX_Q = 30;
    private static final String ID = "[A-Za-z0-9_-]{1,64}";
    private static final Pattern MEDIA = Pattern.compile("([A-Za-z0-9_-]{1,40})\\.(mp4|jpg)");
    private static final Pattern KEY = Pattern.compile("[A-Za-z0-9_-]{1,40}");

    /**
     * SQL: 피드에 보이는 항목(f: feed_item, r: record, u: app_user). 팀 영상은 숨김·준비 상태만 본다. 참여자 영상은 기록·계정이 살아 있고,
     * 기록이 삭제되지 않았고, 평가 전용 기록이 아니고, 본인이 숨기지 않았어야 한다.
     */
    static final String VISIBLE = """
        f.media_state = 'ready' AND f.removed_at IS NULL AND f.admin_hidden_at IS NULL
        AND (f.source = 'team' OR (
              r.id IS NOT NULL AND r.user_id = f.user_id AND r.client_id = f.client_id
          AND u.id IS NOT NULL AND u.owner_id NOT LIKE 'deleted:%'
          AND NOT EXISTS (SELECT 1 FROM app_service.owner_tombstone ot WHERE ot.owner_id = u.owner_id)
          AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = f.user_id AND t.client_id = f.client_id)
          AND NOT EXISTS (SELECT 1 FROM app_service.evaluation_record e WHERE e.record_id = f.record_id)
          AND coalesce((SELECT v.visible FROM app_service.feed_visibility_event v WHERE v.user_id = f.user_id AND v.client_id = f.client_id
                        ORDER BY v.seq DESC LIMIT 1), true)))""";
    static final String JOINS = """
        FROM app_service.feed_item f
        LEFT JOIN app_service.record r ON r.id = f.record_id
        LEFT JOIN app_service.app_user u ON u.id = f.user_id""";

    /** 정렬마다: 정렬 값 SQL, 그 값을 커서에 넣을 형식(SQL 형 변환), 내림차순인지 */
    record Sort(String name, String value, String cast, boolean desc) {}
    static final Map<String, Sort> SORTS = Map.of(
        "base", new Sort("base", "pub_us", "bigint", true),
        "steps", new Sort("steps", "step_count", "int", true),
        "short", new Sort("short", "duration_s", "numeric", false),
        "popular", new Sort("popular", "follow_count", "bigint", true));

    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();
    private final byte[] secret;
    private final long ttlSeconds;
    private final boolean enabled;
    private final Path root;

    /** the feed folder (a method, not the field: this bean is a transaction proxy) */
    Path root() { return root; }

    FeedApi(JdbcTemplate db, AppApi app, @Value("${app.feed.url-secret:}") String secret, @Value("${app.feed.url-ttl-s:900}") long ttlSeconds,
            @Value("${app.feed.enabled:true}") boolean enabled, @Value("${app.feed.root:/srv/robotable-app/feed}") String root) {
        this.db = db; this.app = app; this.ttlSeconds = ttlSeconds; this.enabled = enabled;
        this.root = Path.of(root).toAbsolutePath().normalize();
        if (secret == null || secret.isBlank()) {
            // 비워 두면 시작할 때마다 새 키: 재시작 전 주소는 무효가 되고(최대 15분 끊김) 앱이 목록을 다시 받아 이어 간다
            this.secret = new byte[32];
            new SecureRandom().nextBytes(this.secret);
            log.info("feed media URLs are signed with a per-start key (app.feed.url-secret not set)");
        } else {
            this.secret = secret.getBytes(StandardCharsets.UTF_8);
        }
    }

    // ---------- 서명 주소 ----------
    String sign(String key, String kind, long exp) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret, "HmacSHA256"));
            return Base64.getUrlEncoder().withoutPadding().encodeToString(mac.doFinal((key + "|" + kind + "|" + exp).getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    String url(String key, String kind, long exp) {
        return "/api/app/v1/feed/media/" + key + "." + kind + "?exp=" + exp + "&sig=" + sign(key, kind, exp);
    }

    /** 피드 항목 파일: 팀 영상은 team/<원래 파일 이름>, 참여자 영상은 <feed_item.id> */
    Path file(String source, UUID id, String key, String kind) {
        return "team".equals(source) ? root.resolve("team").resolve(key.substring(1) + "." + kind) : root.resolve(id + "." + kind);
    }

    // ---------- 목록 ----------
    private UUID member(String owner) {
        List<UUID> ids = db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id = ?", UUID.class, owner);
        if (ids.isEmpty()) throw new Reward.Refusal(HttpStatus.FORBIDDEN, "not_registered");
        return ids.get(0);
    }

    static String norm(String q) { return q == null ? "" : q.toLowerCase(Locale.ROOT).replaceAll("\\s", ""); }

    @GetMapping("/feed/videos")
    ResponseEntity<Map<String, Object>> list(@Caller.Owner String owner, @RequestParam(required = false) Integer limit,
                                             @RequestParam(required = false) String cursor, @RequestParam(required = false) String sort,
                                             @RequestParam(required = false) String q) throws Exception {
        UUID me = member(owner);
        if (!enabled) throw new Reward.Refusal(HttpStatus.SERVICE_UNAVAILABLE, "feed_off");
        int n = limit == null ? DEFAULT_LIMIT : limit;
        if (n < 1 || n > MAX_LIMIT) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_limit");
        String sortName = sort == null || sort.isBlank() || "recent".equals(sort) ? "base" : sort;
        Sort s = SORTS.get(sortName);
        if (s == null) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_sort");
        if (q != null && q.length() > MAX_Q) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_query");
        String nq = norm(q);

        List<Object> args = new ArrayList<>();
        StringBuilder where = new StringBuilder("TRUE");
        if (!nq.isEmpty()) {
            where.append(" AND dish_norm LIKE ? ESCAPE '\\'");
            args.add("%" + nq.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%");
        }
        if (cursor != null && !cursor.isBlank()) {
            JsonNode c;
            try { c = json.readTree(Base64.getUrlDecoder().decode(cursor)); }
            catch (RuntimeException e) { throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_cursor"); }
            if (!s.name().equals(c.path("s").asText()) || !nq.equals(c.path("q").asText(""))) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "cursor_mismatch");
            String k = c.path("k").asText(""), id = c.path("id").asText("");
            try { UUID.fromString(id); new BigDecimal(k); }
            catch (RuntimeException e) { throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_cursor"); }
            where.append(" AND (").append(s.value()).append(", id) ").append(s.desc() ? "<" : ">").append(" (?::").append(s.cast()).append(", ?::uuid)");
            args.add(k); args.add(id);
        }
        String dir = s.desc() ? "DESC" : "ASC";
        args.add(me);   // mine
        args.add(n + 1);
        List<Map<String, Object>> rows = db.queryForList("""
            WITH v AS (
              SELECT f.id, f.card_key, f.source, f.user_id, f.portrait, f.letterbox,
                     floor(extract(epoch FROM f.published_at) * 1000000)::bigint AS pub_us,
                     coalesce(r.dish, f.dish) AS dish,
                     regexp_replace(lower(coalesce(r.dish, f.dish)), '\\s', '', 'g') AS dish_norm,
                     coalesce(r.duration_s, f.duration_s) AS duration_s,
                     CASE WHEN f.source = 'team' THEN f.team_by ELSE u.nickname END AS by_name,
                     CASE WHEN f.source = 'team' THEN f.team_steps ELSE s.steps END AS steps,
                     (SELECT count(*) FROM app_service.follow fo WHERE fo.card_key = f.card_key) AS follow_count
              """ + JOINS + """

              LEFT JOIN LATERAL (SELECT steps FROM app_service.step_revision sr WHERE sr.record_id = f.record_id ORDER BY sr.revision DESC LIMIT 1) s ON true
              WHERE\s""" + VISIBLE + """

            ), w AS (SELECT v.*, coalesce(jsonb_array_length(v.steps), 0) AS step_count FROM v)
            SELECT w.*, w.steps::text AS steps_text, (w.user_id IS NOT DISTINCT FROM ?) AS mine FROM w
            WHERE\s""" + where + " ORDER BY " + s.value() + " " + dir + ", id " + dir + " LIMIT ?",
            reorder(args));
        long exp = Instant.now().getEpochSecond() + ttlSeconds;
        List<Map<String, Object>> items = new ArrayList<>();
        for (int i = 0; i < Math.min(n, rows.size()); i++) items.add(item(rows.get(i), exp));
        String next = null;
        if (rows.size() > n) {
            Map<String, Object> last = rows.get(n - 1);
            Map<String, Object> c = new LinkedHashMap<>();
            c.put("s", s.name()); c.put("q", nq); c.put("k", String.valueOf(last.get(s.value()))); c.put("id", last.get("id").toString());
            next = Base64.getUrlEncoder().withoutPadding().encodeToString(json.writeValueAsBytes(c));
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("items", items);
        out.put("next_cursor", next);
        out.put("url_expires_at", Instant.ofEpochSecond(exp).toString());
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(out);
    }

    // the "mine" parameter comes first in the SQL text (the SELECT list), before the search and cursor conditions
    private static Object[] reorder(List<Object> args) {
        List<Object> out = new ArrayList<>();
        out.add(args.get(args.size() - 2));
        out.addAll(args.subList(0, args.size() - 2));
        out.add(args.get(args.size() - 1));
        return out.toArray();
    }

    private Map<String, Object> item(Map<String, Object> r, long exp) throws Exception {
        String key = (String) r.get("card_key");
        List<Map<String, Object>> steps = new ArrayList<>();
        if (r.get("steps_text") != null) {
            for (JsonNode st : json.readTree((String) r.get("steps_text"))) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("label", st.path("label").asText());
                m.put("start", (st.has("start_s") ? st.path("start_s") : st.path("start")).asDouble());
                m.put("end", (st.has("end_s") ? st.path("end_s") : st.path("end")).asDouble());
                steps.add(m);
            }
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", key);
        m.put("dish", r.get("dish"));
        m.put("by", r.get("by_name"));
        m.put("duration", ((BigDecimal) r.get("duration_s")).doubleValue());
        m.put("portrait", r.get("portrait"));
        m.put("letterbox", r.get("letterbox"));
        m.put("steps", steps);
        m.put("step_count", ((Number) r.get("step_count")).intValue());
        m.put("follow_count", ((Number) r.get("follow_count")).longValue());
        m.put("cover_url", url(key, "jpg", exp));
        m.put("video_url", url(key, "mp4", exp));
        m.put("mine", r.get("mine"));
        m.put("team", "team".equals(r.get("source")));   // 팀 영상 9편(표시 이름은 지금 앱과 같은 팀원 이름)
        return m;
    }

    // ---------- 영상·표지 ----------
    @GetMapping("/feed/media/{file}")
    ResponseEntity<Resource> media(@PathVariable String file, @RequestParam(required = false) Long exp, @RequestParam(required = false) String sig) {
        Matcher mt = MEDIA.matcher(file);
        if (!mt.matches()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        String key = mt.group(1), kind = mt.group(2);
        long now = Instant.now().getEpochSecond();
        if (exp == null || sig == null || exp < now || exp > now + ttlSeconds + 60
                || !java.security.MessageDigest.isEqual(sign(key, kind, exp).getBytes(StandardCharsets.UTF_8), sig.getBytes(StandardCharsets.UTF_8)))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        List<Map<String, Object>> rows = db.queryForList("SELECT f.id, f.source, (" + VISIBLE + ") AS visible " + JOINS + " WHERE f.card_key = ?", key);
        if (rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if (!Boolean.TRUE.equals(rows.get(0).get("visible"))) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        Path p = file((String) rows.get(0).get("source"), (UUID) rows.get(0).get("id"), key, kind);
        if (!Files.isRegularFile(p)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        // FileSystemResource body: Spring answers a Range request with 206 and the asked part (영상 넘겨 보기)
        return ResponseEntity.ok().contentType("mp4".equals(kind) ? MediaType.parseMediaType("video/mp4") : MediaType.IMAGE_JPEG)
            .cacheControl(CacheControl.maxAge(600, TimeUnit.SECONDS).cachePrivate())
            .header("X-Content-Type-Options", "nosniff").body(new FileSystemResource(p));
    }

    // ---------- 본인 숨김 ----------
    record VisibleIn(Boolean visible) {}

    @PutMapping("/records/{clientId}/feed")
    @Transactional
    Map<String, Object> setVisible(@Caller.Owner String owner, @PathVariable String clientId, @RequestBody VisibleIn in) {
        if (!clientId.matches(ID) || in == null || in.visible() == null) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        if (app.deleted(user, clientId)) throw new Reward.Refusal(HttpStatus.GONE, "record_deleted");
        // the user row lock orders two changes of the same person, so seq never collides
        db.queryForList("SELECT id FROM app_service.app_user WHERE id = ? FOR UPDATE", UUID.class, user);
        Boolean now = current(user, clientId);
        if (now != in.visible()) {
            int seq = db.queryForObject("SELECT coalesce(max(seq), 0) + 1 FROM app_service.feed_visibility_event WHERE user_id = ? AND client_id = ?",
                Integer.class, user, clientId);
            db.update("INSERT INTO app_service.feed_visibility_event(user_id, client_id, seq, visible) VALUES (?,?,?,?)", user, clientId, seq, in.visible());
        }
        return Map.of("visible", in.visible());
    }

    private boolean current(UUID user, String clientId) {
        List<Boolean> v = db.queryForList("SELECT visible FROM app_service.feed_visibility_event WHERE user_id = ? AND client_id = ? ORDER BY seq DESC LIMIT 1",
            Boolean.class, user, clientId);
        return v.isEmpty() || v.get(0);
    }

    @GetMapping("/records/{clientId}/feed")
    Map<String, Object> getVisible(@Caller.Owner String owner, @PathVariable String clientId) {
        if (!clientId.matches(ID)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        List<String> states = db.queryForList("""
            SELECT media_state FROM app_service.feed_item WHERE user_id = ? AND client_id = ? AND removed_at IS NULL""", String.class, user, clientId);
        String state;
        if (!states.isEmpty()) state = "ready".equals(states.get(0)) ? "ready" : "pending".equals(states.get(0)) ? "pending" : "none";
        else state = Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.analysis_result_binding b JOIN app_service.record r ON r.id = b.record_id
                           WHERE r.user_id = ? AND r.client_id = ?)
               AND NOT EXISTS (SELECT 1 FROM app_service.feed_item f JOIN app_service.record r ON r.id = f.record_id WHERE r.user_id = ? AND r.client_id = ?)""",
            Boolean.class, user, clientId, user, clientId)) ? "pending" : "none";
        if (app.deleted(user, clientId)) state = "none";
        return Map.of("visible", current(user, clientId), "state", state);
    }

    // ---------- 관리자 ----------
    @GetMapping("/admin/feed")
    Map<String, Object> adminList(@Caller.Admin String admin, @RequestParam(required = false) String state) {
        String filter = switch (state == null ? "" : state) {
            case "" -> "TRUE";
            case "ready", "pending", "failed", "removed" -> "f.media_state = '" + state + "'";
            case "hidden" -> "f.admin_hidden_at IS NOT NULL";
            case "visible" -> VISIBLE;
            default -> throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "bad_state");
        };
        long exp = Instant.now().getEpochSecond() + ttlSeconds;
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> r : db.queryForList("""
                SELECT f.id, f.card_key, f.source, coalesce(r.dish, f.dish) AS dish,
                       CASE WHEN f.source = 'team' THEN f.team_by ELSE u.nickname END AS by_name,
                       f.media_state, f.media_error, f.attempts, f.video_bytes, f.published_at, f.ready_at,
                       f.admin_hidden_at, f.admin_hidden_reason, f.admin_hidden_by, f.removed_at, f.remove_reason,
                       (""" + VISIBLE + ") AS visible " + JOINS + " WHERE " + filter + " ORDER BY f.published_at DESC, f.id DESC LIMIT 500")) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", r.get("card_key")); m.put("source", r.get("source")); m.put("dish", r.get("dish")); m.put("by", r.get("by_name"));
            m.put("media_state", r.get("media_state")); m.put("media_error", r.get("media_error")); m.put("attempts", r.get("attempts"));
            m.put("video_bytes", r.get("video_bytes")); m.put("published_at", String.valueOf(r.get("published_at")));
            m.put("ready_at", r.get("ready_at") == null ? null : String.valueOf(r.get("ready_at")));
            m.put("admin_hidden_at", r.get("admin_hidden_at") == null ? null : String.valueOf(r.get("admin_hidden_at")));
            m.put("admin_hidden_reason", r.get("admin_hidden_reason")); m.put("admin_hidden_by", r.get("admin_hidden_by"));
            m.put("removed_at", r.get("removed_at") == null ? null : String.valueOf(r.get("removed_at"))); m.put("remove_reason", r.get("remove_reason"));
            m.put("visible", r.get("visible"));
            if ("ready".equals(r.get("media_state"))) {
                // 미리 보기용 서명 주소: 숨긴 항목은 미디어 요청에서 403이므로, 숨기기 전에 훑어보는 데 쓴다
                m.put("cover_url", url((String) r.get("card_key"), "jpg", exp));
                m.put("video_url", url((String) r.get("card_key"), "mp4", exp));
            }
            out.add(m);
        }
        return Map.of("items", out);
    }

    record HideIn(String reason) {}

    @PostMapping("/admin/feed/{key}/hide")
    Map<String, Object> hide(@Caller.Admin String admin, @PathVariable String key, @RequestBody(required = false) HideIn in) {
        if (!KEY.matcher(key).matches()) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        String reason = in == null || in.reason() == null ? null : in.reason().strip();
        if (reason != null && reason.length() > 200) throw new Reward.Refusal(HttpStatus.BAD_REQUEST, "reason_too_long");
        int n = db.update("""
            UPDATE app_service.feed_item SET admin_hidden_at = coalesce(admin_hidden_at, clock_timestamp()), admin_hidden_reason = ?, admin_hidden_by = ?
            WHERE card_key = ?""", reason, admin.length() > 160 ? admin.substring(0, 160) : admin, key);
        if (n == 0) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return Map.of("id", key, "hidden", true);
    }

    @PostMapping("/admin/feed/{key}/unhide")
    Map<String, Object> unhide(@Caller.Admin String admin, @PathVariable String key) {
        if (!KEY.matcher(key).matches()) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        int n = db.update("UPDATE app_service.feed_item SET admin_hidden_at = NULL, admin_hidden_reason = NULL, admin_hidden_by = NULL WHERE card_key = ?", key);
        if (n == 0) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return Map.of("id", key, "hidden", false);
    }

    @ExceptionHandler(Reward.Refusal.class)
    ResponseEntity<Map<String, Object>> refused(Reward.Refusal r) { return ResponseEntity.status(r.status).body(Map.of("error", r.code)); }
}
