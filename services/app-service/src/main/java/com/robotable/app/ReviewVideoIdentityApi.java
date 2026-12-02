package com.robotable.app;

import java.util.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/** A late source hash is a client assertion until bytes are independently verified. */
@RestController
@RequestMapping("/api/app/v1/reviews/{reviewId}/video-identity")
class ReviewVideoIdentityApi {
    private final JdbcTemplate db; private final AppApi app;
    ReviewVideoIdentityApi(JdbcTemplate db,AppApi app) {this.db=db;this.app=app;}
    record Claim(@NotNull @Pattern(regexp="[0-9a-f]{64}") String video_sha256,@NotNull @Positive Long video_size_bytes) {}
    @PostMapping @Transactional
    ResponseEntity<Map<String,Object>> claim(@Caller.Owner String owner,@PathVariable UUID reviewId,@Valid @RequestBody Claim in) {
        UUID user=app.userId(owner);
        var rows=db.queryForList("SELECT video_sha256,video_size_bytes FROM app_service.review_session WHERE id=? AND user_id=? FOR UPDATE",reviewId,user);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var initial=rows.get(0);
        if(initial.get("video_sha256")!=null && (!in.video_sha256().equals(initial.get("video_sha256")) || !in.video_size_bytes().equals(initial.get("video_size_bytes"))))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"video identity differs from initial claim");
        int n=db.update("INSERT INTO app_service.review_video_claim(review_id,video_sha256,video_size_bytes) VALUES (?,?,?) ON CONFLICT(review_id) DO NOTHING",reviewId,in.video_sha256(),in.video_size_bytes());
        var saved=db.queryForMap("SELECT video_sha256,video_size_bytes FROM app_service.review_video_claim WHERE review_id=?",reviewId);
        if(!in.video_sha256().equals(saved.get("video_sha256")) || !in.video_size_bytes().equals(saved.get("video_size_bytes")))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"a different video identity is already claimed");
        return ResponseEntity.status(n==1?HttpStatus.CREATED:HttpStatus.OK).body(Map.of("review_id",reviewId,"duplicate",n==0,"video_identity_source","client_reported"));
    }
    @GetMapping
    Map<String,Object> get(@Caller.Owner String owner,@PathVariable UUID reviewId) {
        UUID user=app.userId(owner);
        var rows=db.queryForList("""
            SELECT coalesce(s.video_sha256,c.video_sha256) AS video_sha256,coalesce(s.video_size_bytes,c.video_size_bytes) AS video_size_bytes
              FROM app_service.review_session s LEFT JOIN app_service.review_video_claim c ON c.review_id=s.id WHERE s.id=? AND s.user_id=?
            """,reviewId,user);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var out=new LinkedHashMap<String,Object>(rows.get(0));out.put("video_identity_source",out.get("video_sha256")==null?"unknown":"client_reported");return out;
    }
}
