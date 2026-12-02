package com.robotable.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;

/**
 * 내 기록의 원본 영상 돌려받기 (S15P31E109-938). 로그아웃하면 휴대폰의 기록·영상을 지우고(-936) 다시 로그인하면 단계·제목·표지만 돌아온다.
 * 판독을 위해 올린 원본은 request-service에 남아 있으니, 숏폼처럼 영상이 필요한 기능이 그 원본을 다시 받아 휴대폰에 둔다.
 * <ul>
 *   <li>{@code GET /records/{clientId}/original}: 로그인한 본인 기록만. 서버에 원본이 있으면 {@code {state:"ready", url, size_bytes}}
 *       (url은 15분 서명 주소), 없으면(판독 전 직접 나눈 기록, 보관 기한·동의 철회로 지워짐, 기록 삭제) {@code {state:"none"}}.</li>
 *   <li>{@code GET /records/original/{upload}.mp4?exp&sig}: 휴대폰의 파일 내려받기는 Authorization 머리말 없이 부르므로 피드 영상처럼 서명만 본다.</li>
 * </ul>
 * 원본을 찾는 곳: 판독 결과 묶음(analysis_result_binding, 서버가 원본을 읽은 기록)의 최신 업로드, 없으면 리워드 제출 영상(record_video,
 * 지워지지 않은 것). request-service가 'finalized'라고 답한 것만 준다.
 */
@RestController
@RequestMapping("/api/app/v1")
class RecordOriginalApi {
    private static final String ID = "[A-Za-z0-9_-]{1,64}";
    private static final Pattern FILE = Pattern.compile("([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\\.mp4");
    static final String KIND = "original";
    static final long TTL_S = 900;

    private final JdbcTemplate db;
    private final AppApi app;
    private final VideoStore store;
    private final FeedApi signer;

    RecordOriginalApi(JdbcTemplate db, AppApi app, VideoStore store, FeedApi signer) {
        this.db = db; this.app = app; this.store = store; this.signer = signer;
    }

    @GetMapping("/records/{clientId}/original")
    Map<String, Object> original(@Caller.Owner String owner, @PathVariable String clientId) {
        if (!clientId.matches(ID)) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        UUID user = app.userId(owner);
        Map<String, Object> out = new LinkedHashMap<>();
        if (app.deleted(user, clientId)) { out.put("state", "none"); return out; }
        for (UUID upload : uploads(user, clientId)) {
            VideoStore.Upload u;
            try { u = store.describe(upload); }
            catch (VideoStore.Gone e) { continue; }
            catch (VideoStore.Down e) { throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE); }
            if (!"finalized".equals(u.state())) continue;
            long exp = Instant.now().getEpochSecond() + TTL_S;
            out.put("state", "ready");
            out.put("url", "/api/app/v1/records/original/" + upload + ".mp4?exp=" + exp + "&sig=" + signer.sign(upload.toString(), KIND, exp));
            out.put("size_bytes", u.size());
            return out;
        }
        out.put("state", "none");
        return out;
    }

    /** 이 사람 기록의 원본 업로드 후보, 새것부터 */
    List<UUID> uploads(UUID user, String clientId) {
        return db.queryForList("""
            SELECT upload FROM (
              SELECT b.source_upload_id AS upload, b.created_at AS at, 0 AS pref FROM app_service.analysis_result_binding b
                JOIN app_service.record r ON r.id = b.record_id WHERE r.user_id = ? AND r.client_id = ?
              UNION ALL
              SELECT v.upload_id, v.registered_at, 1 FROM app_service.record_video v
                JOIN app_service.record r ON r.id = v.record_id
               WHERE r.user_id = ? AND r.client_id = ? AND v.purged_at IS NULL AND v.finalized_at IS NOT NULL
            ) c ORDER BY pref, at DESC LIMIT 5""", UUID.class, user, clientId, user, clientId);
    }

    @GetMapping("/records/original/{file}")
    ResponseEntity<StreamingResponseBody> download(@PathVariable String file, @RequestParam(required = false) Long exp, @RequestParam(required = false) String sig) {
        Matcher m = FILE.matcher(file);
        if (!m.matches()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        String upload = m.group(1);
        long now = Instant.now().getEpochSecond();
        if (exp == null || sig == null || exp < now || exp > now + TTL_S + 60
                || !java.security.MessageDigest.isEqual(signer.sign(upload, KIND, exp).getBytes(StandardCharsets.UTF_8), sig.getBytes(StandardCharsets.UTF_8)))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        UUID id = UUID.fromString(upload);
        VideoStore.Upload u;
        InputStream in;
        try {
            u = store.describe(id);
            if (!"finalized".equals(u.state())) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
            in = store.open(id);
        } catch (VideoStore.Gone e) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        } catch (VideoStore.Down | IOException e) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
        }
        StreamingResponseBody body = (os) -> { try (InputStream src = in) { src.transferTo(os); } };
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("video/mp4")).contentLength(u.size())
            .cacheControl(CacheControl.noStore()).header("X-Content-Type-Options", "nosniff").body(body);
    }
}
