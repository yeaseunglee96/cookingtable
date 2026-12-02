package com.robotable.app;

import java.math.*;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;

/** Only a current-consent, already-exported and SHA-verified source can supply a frame denominator. */
@RestController
@RequestMapping("/api/app/v1/admin/reviews")
class ReviewFrameEvidenceApi {
    private final JdbcTemplate db; private final VideoRetention retention;
    private final JsonMapper json=JsonMapper.builder().build();
    @Value("${app.review.frame-probe.enabled:false}") boolean enabled;
    @Value("${app.review.frame-probe.ffmpeg:ffmpeg}") String ffmpeg;
    ReviewFrameEvidenceApi(JdbcTemplate db,VideoRetention retention) {this.db=db;this.retention=retention;}
    record Request(@NotNull UUID batch_id,@NotBlank @Pattern(regexp="[A-Za-z0-9_-]{1,64}") String record_client_id) {}
    @PostMapping("/{reviewId}/frame-evidence")
    @Transactional
    Map<String,Object> inspect(@Caller.Admin String admin,@PathVariable UUID reviewId,@Valid @RequestBody Request in) throws Exception {
        if(!enabled) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var sessions=db.queryForList("SELECT s.user_id,s.read_id,coalesce(s.video_sha256,c.video_sha256) AS video_sha256,coalesce(s.video_size_bytes,c.video_size_bytes) AS video_size_bytes FROM app_service.review_session s LEFT JOIN app_service.review_video_claim c ON c.review_id=s.id WHERE s.id=? FOR UPDATE OF s",reviewId);
        if(sessions.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var session=sessions.get(0); UUID owner=(UUID)session.get("user_id"),read=(UUID)session.get("read_id");
        var records=db.queryForList("SELECT id FROM app_service.record WHERE user_id=? AND client_id=? FOR SHARE",owner,in.record_client_id());
        if(records.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        UUID record=(UUID)records.get(0).get("id");
        // A client claim links the reviewed reading to this record; it does not prove the model saw those bytes.
        if(session.get("video_sha256")==null || db.queryForList("""
            SELECT 1 FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id
            WHERE r.id=? AND r.user_id=? AND coalesce(d.record_client_id,r.record_client_id)=?
            """,Integer.class,read,owner,in.record_client_id()).isEmpty()) throw bad("review has no matching asserted source identity");
        var rows=db.queryForList("""
            SELECT v.upload_id,v.sha256,v.size_bytes,b.destination,i.item_ref
              FROM app_service.record_video v
              JOIN app_service.export_item_status i ON i.record_id=v.record_id AND i.item_ref=v.record_id::text||'.mp4'
              JOIN app_service.export_batch b ON b.id=i.batch_id
              JOIN app_service.export_item raw ON raw.batch_id=i.batch_id AND raw.item_ref=i.item_ref
             WHERE v.record_id=? AND v.superseded_at IS NULL AND v.purged_at IS NULL
               AND v.finalized_at IS NOT NULL AND b.id=? AND b.kind='candidate_video' AND b.state='complete'
               AND i.now_state='allowed' AND i.copy_state='present' AND raw.server_deleted_at IS NULL
            """,record,in.batch_id());
        if(rows.size()!=1) throw bad("consented current exported video is unavailable");
        var v=rows.get(0); String sha=(String)v.get("sha256"); long size=((Number)v.get("size_bytes")).longValue();
        if(!sha.equals(session.get("video_sha256")) || !Objects.equals(size,session.get("video_size_bytes")) || size>536870912L) throw bad("video identity mismatch or size limit exceeded");
        Path file=retention.copyPath((String)v.get("destination"),(String)v.get("item_ref"));
        if(file==null || !Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS) || !file.toRealPath().getParent().equals(file.getParent().toRealPath())) throw bad("export source is unavailable");
        ReviewFrameProbe.Evidence evidence;
        try {evidence=ReviewFrameProbe.inspect(ffmpeg,file,sha,size,Duration.ofSeconds(60));}
        catch(Exception failure) {throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT,"source decoding or verification failed");}
        UUID upload=(UUID)v.get("upload_id"), id=UUID.randomUUID();
        int n=db.update("""
            INSERT INTO app_service.review_frame_evidence(id,review_id,record_id,upload_id,batch_id,video_sha256,size_bytes,pts_sha256,time_base_num,time_base_den,original_pts,frame_count)
            VALUES (?,?,?,?,?,?,?,?,?,?,?::jsonb,?) ON CONFLICT(review_id,upload_id) DO NOTHING
            """,id,reviewId,record,upload,in.batch_id(),sha,size,evidence.ptsSha256(),evidence.timeBaseNumerator(),evidence.timeBaseDenominator(),json.writeValueAsString(evidence.originalPts()),evidence.originalPts().size());
        var saved=db.queryForMap("SELECT id,pts_sha256 FROM app_service.review_frame_evidence WHERE review_id=? AND upload_id=?",reviewId,upload);
        if(!evidence.ptsSha256().equals(saved.get("pts_sha256"))) throw new ResponseStatusException(HttpStatus.CONFLICT,"previous frame manifest differs");
        var result=summary(reviewId,evidence); result.put("evidence_id",saved.get("id"));result.put("duplicate",n==0);return result;
    }
    private Map<String,Object> summary(UUID reviewId,ReviewFrameProbe.Evidence evidence) {
        var ranges=new ArrayList<ReviewFrameProbe.Range>();
        for(var row:db.queryForList("SELECT payload::text AS payload FROM app_service.review_event WHERE session_id=? AND kind='dissatisfied'",reviewId)) {
            var node=json.readTree((String)row.get("payload")).path("problem_seconds");
            if(node.isArray()) for(var r:node) ranges.add(new ReviewFrameProbe.Range(new BigDecimal(r.path("start_s").asText()),new BigDecimal(r.path("end_s").asText())));
        }
        long count=ReviewFrameProbe.count(evidence,ranges); int denominator=evidence.originalPts().size();
        Map<String,Object> out=new LinkedHashMap<>();
        out.put("source_sha256",evidence.videoSha256());out.put("pts_sha256",evidence.ptsSha256());
        out.put("time_base_num",evidence.timeBaseNumerator());out.put("time_base_den",evidence.timeBaseDenominator());
        out.put("frame_count",denominator);out.put("problem_frame_count",ranges.isEmpty()?null:count);
        out.put("problem_frame_ratio",ranges.isEmpty()?null:BigDecimal.valueOf(count).divide(BigDecimal.valueOf(denominator),12,RoundingMode.HALF_UP));
        out.put("mapping","decoded_pts_relative_to_first_frame_half_open");
        out.put("review_video_binding","client_asserted_sha256_not_server_observed_model_input");
        out.put("verified_same_video_quality_ratio",null);
        return out;
    }
    private static ResponseStatusException bad(String message) {return new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT,message);}
}
