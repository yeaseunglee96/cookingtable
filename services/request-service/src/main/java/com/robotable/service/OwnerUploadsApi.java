package com.robotable.service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

/**
 * S15P31E109-955: 참여 대시보드가 "이 사람이 영상을 몇 편 올렸는지"를 알 수 있게, 한 계정(owner)이 올린 업로드 목록을 돌려준다.
 *
 * 앱 서비스와 이 서비스는 DB가 따로라서, 앱 서비스가 업로드 기록을 직접 읽을 수 없다. 그래서 DeliveryApi와 같은 문을 쓴다:
 * 같은 서버의 127.0.0.1에서만 열리고(/internal/은 Nginx가 넘기지 않는다), 공유 키(X-Internal-Key = service.internal-key)가 맞아야 한다.
 * 키가 설정되지 않은 서버에서는 404로 문이 없다. 사용자 로그인으로는 열리지 않는다(ProdJwtSecurity·LocalSecurity의 /internal/v1/delivery/**).
 *
 * 읽기 전용이다. 무엇을 "한 편"으로 셀지는 앱 서비스가 정한다. 여기서는 업로드마다 상태·해시·시각과 분석 요청 결과만 알려 준다.
 */
@RestController
public class OwnerUploadsApi {
    private final JdbcTemplate db;
    private final byte[] keyDigest;

    @org.springframework.beans.factory.annotation.Autowired
    OwnerUploadsApi(DataSource ds,@Value("${service.internal-key:}") String key) {
        this.db=ds==null?null:new JdbcTemplate(ds);this.keyDigest=key.isBlank()?null:sha256(key);
    }

    private static byte[] sha256(String text) {
        try {return MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));}
        catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }

    /** DeliveryApi와 같은 규칙: 키 미설정 -> 404, 키가 없거나 틀림 -> 401. 양쪽을 해시해 비교하므로 어떤 키든 걸리는 시간이 같다. */
    private void authorize(String presented) {
        if(keyDigest==null)throw new Problem(404,"not_found");
        if(presented==null||!MessageDigest.isEqual(keyDigest,sha256(presented)))throw new Problem(401,"unauthorized");
    }

    /**
     * 한 계정의 업로드 목록(최근 것부터, 최대 500건). analysis는 그 업로드로 만든 분석 요청들의 결과를 하나로 줄인 값이다:
     * 하나라도 성공했으면 succeeded, 아직 도는 것이 있으면 pending, 전부 실패·취소면 failed, 요청이 없으면 none.
     */
    @GetMapping("/internal/v1/delivery/owner-uploads")
    Map<String,Object> list(@RequestHeader(value="X-Internal-Key",required=false) String key,@RequestParam("owner_id") String owner) {
        authorize(key);
        if(owner==null||owner.isBlank()||owner.length()>200)throw new Problem(400,"invalid_input");
        var rows=db.queryForList("""
            SELECT u.id::text AS upload_id,u.sha256,u.size_bytes,u.state,
                   to_json(u.created_at)#>>'{}' AS created_at,to_json(u.finalized_at)#>>'{}' AS finalized_at,to_json(u.purged_at)#>>'{}' AS purged_at,
                   CASE WHEN u.input_id IS NULL THEN 'none'
                        WHEN EXISTS (SELECT 1 FROM robotable_service.request q WHERE q.input_id=u.input_id AND q.state='succeeded') THEN 'succeeded'
                        WHEN EXISTS (SELECT 1 FROM robotable_service.request q WHERE q.input_id=u.input_id AND q.state IN ('queued','running','publishing')) THEN 'pending'
                        WHEN EXISTS (SELECT 1 FROM robotable_service.request q WHERE q.input_id=u.input_id) THEN 'failed'
                        ELSE 'none' END AS analysis
              FROM robotable_service.upload_session u
             WHERE u.owner_id=?
             ORDER BY u.created_at DESC
             LIMIT 500
            """,owner);
        var body=new LinkedHashMap<String,Object>();body.put("owner_id",owner);body.put("uploads",rows);
        return body;
    }
}
