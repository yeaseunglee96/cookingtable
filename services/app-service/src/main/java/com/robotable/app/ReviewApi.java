package com.robotable.app;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;

/** Explicit review history; a missing response is never counted as acceptance. */
@RestController
@RequestMapping("/api/app/v1")
class ReviewApi {
    private final JdbcTemplate db;
    private final AppApi app;
    private final JsonMapper json = JsonMapper.builder().build();
    ReviewApi(JdbcTemplate db, AppApi app) { this.db = db; this.app = app; }

    record Start(@NotBlank @Pattern(regexp="[A-Za-z0-9_.:-]{8,64}") String client_review_id,
                 @NotNull UUID read_id, @Pattern(regexp="[0-9a-f]{64}") String video_sha256,
                 @Positive Long video_size_bytes, OffsetDateTime client_observed_at, @DecimalMin(value="0",inclusive=false) @Digits(integer=6,fraction=3) BigDecimal video_duration_s, UUID previous_review_id) {}
    record SecondsRange(@NotNull @DecimalMin("0") BigDecimal start_s, @NotNull @DecimalMin("0") BigDecimal end_s) {}
    record FrameRange(@NotNull @Min(0) Long start_frame, @NotNull @Min(0) Long end_frame) {}
    record Event(@NotBlank @Pattern(regexp="[A-Za-z0-9_.:-]{8,64}") String client_event_id,
                 @NotBlank @Pattern(regexp="accepted_unchanged|corrected|dissatisfied|abandoned|relabel_requested|relabel_result|followup_satisfaction") String kind,
                 @Min(1) Integer revision, @Size(max=100) List<@NotNull @Valid SecondsRange> problem_seconds,
                 @Size(max=100) List<@NotNull @Valid FrameRange> problem_frames, @Positive Long reported_frame_count,
                 @Size(max=1000) String comment, @Size(max=10) List<@NotNull @Pattern(regexp="[a-z0-9_]{1,40}") String> reasons,
                 UUID reference_event_id, UUID result_read_id, UUID rating_id, @Pattern(regexp="satisfied|dissatisfied") String satisfaction, UUID review_revision_id,
                 @Size(min=1,max=100) List<Map<String,Object>> accepted_steps) {}

    @PostMapping("/records/{clientId}/reviews")
    @Transactional
    ResponseEntity<Map<String,Object>> start(@Caller.Owner String owner, @PathVariable String clientId, @Valid @RequestBody Start in) {
        UUID user = app.userId(owner), record = app.recordId(user, clientId);
        BigDecimal duration=db.queryForObject("SELECT duration_s FROM app_service.record WHERE id=? FOR UPDATE", BigDecimal.class, record);
        if (in.previous_review_id()!=null) throw bad("follow-up requires the read-based review route");
        if ((in.video_sha256() == null) != (in.video_size_bytes() == null)) throw bad("digest and size must be supplied together");
        if (db.queryForList("""
            SELECT 1 FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id
             WHERE r.id=? AND r.user_id=? AND coalesce(d.record_client_id,r.record_client_id)=?
            """, Integer.class, in.read_id(), user, clientId).isEmpty()) throw bad("draft is not bound to this record");
        UUID id = UUID.randomUUID();
        String source = in.video_sha256() == null ? "unknown" : "client_reported";
        int n = db.update("""
            INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_sha256,video_size_bytes,video_identity_source,video_duration_s,client_observed_at)
            VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING
            """, id,user,record,in.client_review_id(),in.read_id(),in.video_sha256(),in.video_size_bytes(),source,duration,in.client_observed_at());
        var rows = db.queryForList("SELECT id,record_id,read_id,video_sha256,video_size_bytes,client_observed_at IS NOT DISTINCT FROM ?::timestamptz AS observed_matches FROM app_service.review_session WHERE user_id=? AND client_review_id=?",in.client_observed_at(),user,in.client_review_id());
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT,"initial review already exists");
        var row=rows.get(0);
        if (!record.equals(row.get("record_id")) || !in.read_id().equals(row.get("read_id")) ||
            !Objects.equals(in.video_sha256(), row.get("video_sha256")) || !Objects.equals(in.video_size_bytes(),row.get("video_size_bytes")) || !Boolean.TRUE.equals(row.get("observed_matches")))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"review id already used for different input");
        return ResponseEntity.status(n == 1 ? HttpStatus.CREATED : HttpStatus.OK)
            .body(Map.of("review_id",row.get("id"),"duplicate",n == 0,"video_identity_source",source));
    }

    /** Register an exposed draft without creating a record or awarding points. */
    @PostMapping("/reads/{readId}/reviews")
    @Transactional
    ResponseEntity<Map<String,Object>> startReading(@Caller.Owner String owner,@PathVariable UUID readId,@Valid @RequestBody Start in) {
        UUID user=app.userId(owner);
        if (!readId.equals(in.read_id()) || in.video_duration_s()==null || (in.video_sha256()==null)!=(in.video_size_bytes()==null)) throw bad("reading, duration and paired video identity are required");
        if(db.queryForList("SELECT 1 FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=? AND r.user_id=? FOR UPDATE OF r",Integer.class,readId,user).isEmpty())
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if(in.previous_review_id()!=null && db.queryForList("SELECT 1 FROM app_service.review_session s WHERE s.id=? AND s.user_id=? AND s.read_id=? AND EXISTS (SELECT 1 FROM app_service.review_event e WHERE e.session_id=s.id AND e.kind IN ('accepted_unchanged','corrected'))",Integer.class,in.previous_review_id(),user,readId).isEmpty())
            throw bad("previous review belongs to another user or reading");
        String source=in.video_sha256()==null ? "unknown" : "client_reported";
        int n=db.update("""
            INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_sha256,video_size_bytes,video_identity_source,video_duration_s,client_observed_at,previous_review_id)
            VALUES (?,?,NULL,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING
            """,UUID.randomUUID(),user,in.client_review_id(),readId,in.video_sha256(),in.video_size_bytes(),source,in.video_duration_s(),in.client_observed_at(),in.previous_review_id());
        var prior=db.queryForList("""
            SELECT id,record_id,read_id,video_sha256,video_size_bytes,video_duration_s,previous_review_id,
                   client_observed_at IS NOT DISTINCT FROM ?::timestamptz AS observed_matches
              FROM app_service.review_session WHERE user_id=? AND client_review_id=?
            """,in.client_observed_at(),user,in.client_review_id());
        if(prior.isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT,"initial review already exists");
        var row=prior.get(0);
        if(row.get("record_id")!=null || !readId.equals(row.get("read_id")) || !Objects.equals(in.video_sha256(),row.get("video_sha256")) ||
           !Objects.equals(in.video_size_bytes(),row.get("video_size_bytes")) || !Objects.equals(in.previous_review_id(),row.get("previous_review_id")) || ((BigDecimal)row.get("video_duration_s")).compareTo(in.video_duration_s())!=0 || !Boolean.TRUE.equals(row.get("observed_matches")))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"review id already used for different input");
        return ResponseEntity.status(n==1 ? HttpStatus.CREATED : HttpStatus.OK).body(Map.of("review_id",row.get("id"),"duplicate",n==0,"video_identity_source",source,"duration_source","client_reported"));
    }
    record Change(@NotBlank @Pattern(regexp="[A-Za-z0-9_.:-]{8,64}") String client_change_id,
                  @NotBlank @Pattern(regexp="label_change|boundary_move|segment_move|split|merge|delete") String kind,
                  @NotNull @Size(min=1,max=100) List<Map<String,Object>> before,
                  @NotNull @Size(min=1,max=100) List<Map<String,Object>> after, OffsetDateTime client_changed_at) {}
    record Revision(@NotBlank @Pattern(regexp="[A-Za-z0-9_.:-]{8,64}") String client_revision_id,
                    @NotNull @Size(min=1,max=100) List<Map<String,Object>> steps,
                    UUID parent_revision_id, @Size(min=1,max=100) List<@NotNull @Valid Change> changes) {}
    @PostMapping("/reviews/{reviewId}/revisions")
    @Transactional
    ResponseEntity<Map<String,Object>> revision(@Caller.Owner String owner,@PathVariable UUID reviewId,@Valid @RequestBody Revision in) throws Exception {
        UUID user=app.userId(owner);
        var rows=db.queryForList("SELECT video_duration_s,read_id FROM app_service.review_session WHERE id=? AND user_id=? FOR UPDATE",reviewId,user);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        BigDecimal duration=(BigDecimal)rows.get(0).get("video_duration_s");
        if(duration==null) throw bad("duration is unknown");
        checkReviewSteps(in.steps(),duration);
        if(in.parent_revision_id()!=null && in.changes()==null) throw bad("parent requires changes");
        if(in.changes()!=null) {
            List<Map<String,Object>> previous;
            if(in.parent_revision_id()==null) {
                String draft=db.queryForObject("SELECT steps::text FROM app_service.step_read_draft WHERE read_id=?",String.class,rows.get(0).get("read_id"));
                previous=json.readValue(draft,new TypeReference<List<Map<String,Object>>>(){});
            } else {
                var parents=db.queryForList("""
                    WITH RECURSIVE lineage AS (
                      SELECT id,previous_review_id FROM app_service.review_session WHERE id=? AND user_id=?
                      UNION ALL SELECT s.id,s.previous_review_id FROM app_service.review_session s JOIN lineage l ON s.id=l.previous_review_id WHERE s.user_id=?
                    ) SELECT r.steps::text AS steps FROM app_service.review_revision r JOIN lineage l ON l.id=r.session_id WHERE r.id=?
                    """,reviewId,user,user,in.parent_revision_id());
                if(parents.isEmpty()) throw bad("parent revision is not in this review lineage");
                previous=json.readValue((String)parents.get(0).get("steps"),new TypeReference<List<Map<String,Object>>>(){});
            }
            Set<String> ids=new HashSet<>();
            for(Change change:in.changes()) {
                if(!ids.add(change.client_change_id())) throw bad("duplicate change id");
                checkReviewSteps(change.before(),duration);
                checkReviewSteps(change.after(),duration);
                if(!sameSteps(previous,change.before()) || sameSteps(change.before(),change.after())) throw bad("change snapshots do not form a chain");
                checkChangeKind(change);
                previous=change.after();
            }
            if(!sameSteps(previous,in.steps())) throw bad("last change does not match revision");
        }
        String steps=json.writeValueAsString(in.steps());
        String changes=in.changes()==null ? null : json.writeValueAsString(in.changes().stream().map(change->{
            Map<String,Object> item=new LinkedHashMap<>(); item.put("client_change_id",change.client_change_id()); item.put("kind",change.kind());
            item.put("before",change.before());item.put("after",change.after());
            if(change.client_changed_at()!=null) item.put("client_changed_at",change.client_changed_at());
            return item;
        }).toList());
        int n=db.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps,parent_revision_id,changes) VALUES (?,?,?,?::jsonb,?,?::jsonb) ON CONFLICT(session_id,client_revision_id) DO NOTHING",UUID.randomUUID(),reviewId,in.client_revision_id(),steps,in.parent_revision_id(),changes);
        var saved=db.queryForMap("SELECT id,steps::text AS steps,parent_revision_id,changes::text AS changes FROM app_service.review_revision WHERE session_id=? AND client_revision_id=?",reviewId,in.client_revision_id());
        if(!json.readTree(steps).equals(json.readTree((String)saved.get("steps"))) || !Objects.equals(in.parent_revision_id(),saved.get("parent_revision_id")) || !Objects.equals(changes==null?null:json.readTree(changes),saved.get("changes")==null?null:json.readTree((String)saved.get("changes")))) throw new ResponseStatusException(HttpStatus.CONFLICT,"revision id already used for different input");
        return ResponseEntity.status(n==1 ? HttpStatus.CREATED : HttpStatus.OK).body(Map.of("review_revision_id",saved.get("id"),"duplicate",n==0));
    }
    @PostMapping("/reviews/{reviewId}/events")
    @Transactional
    ResponseEntity<Map<String,Object>> eventReading(@Caller.Owner String owner,@PathVariable UUID reviewId,@Valid @RequestBody Event in) throws Exception {
        return append(owner,null,reviewId,in);
    }
    @PostMapping("/records/{clientId}/reviews/{reviewId}/events")
    @Transactional
    ResponseEntity<Map<String,Object>> event(@Caller.Owner String owner, @PathVariable String clientId, @PathVariable UUID reviewId,
                                             @Valid @RequestBody Event in) throws Exception {
        return append(owner,clientId,reviewId,in);
    }
    private ResponseEntity<Map<String,Object>> append(String owner,String clientId,UUID reviewId,Event in) throws Exception {
        UUID user=app.userId(owner), record=clientId==null ? null : app.recordId(user,clientId);
        var sessions=clientId==null ? db.queryForList("SELECT read_id,video_duration_s,record_id FROM app_service.review_session WHERE id=? AND user_id=? FOR UPDATE",reviewId,user)
            : db.queryForList("SELECT read_id,video_duration_s,record_id FROM app_service.review_session WHERE id=? AND user_id=? AND record_id=? FOR UPDATE",reviewId,user,record);
        if (sessions.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        if(clientId==null) record=(UUID)sessions.get(0).get("record_id");
        boolean completion=in.kind().equals("accepted_unchanged") || in.kind().equals("corrected");
        boolean detached=sessions.get(0).get("record_id")==null;
        if (!detached && completion != (in.revision()!=null)) throw bad("completion requires revision; other events do not");
        if (detached && (in.revision()!=null || in.kind().equals("accepted_unchanged") != (in.accepted_steps()!=null) || in.kind().equals("corrected") != (in.review_revision_id()!=null))) throw bad("completion requires its matching snapshot or review revision");
        if (!detached && (in.accepted_steps()!=null || in.review_revision_id()!=null)) throw bad("unexpected standalone completion fields");
        boolean hasRanges=in.problem_seconds()!=null || in.problem_frames()!=null || in.reported_frame_count()!=null;
        if ((hasRanges || in.comment()!=null || in.reasons()!=null) && !in.kind().equals("dissatisfied")) throw bad("problem details belong to dissatisfaction");
        if(in.kind().equals("dissatisfied") && (in.comment()==null || in.comment().isBlank()) &&
            (in.reasons()==null || in.reasons().isEmpty()) && (in.problem_seconds()==null || in.problem_seconds().isEmpty()) &&
            (in.problem_frames()==null || in.problem_frames().isEmpty())) throw bad("dissatisfaction needs an opinion, reason or interval");
        boolean needsRef=List.of("relabel_requested","relabel_result","followup_satisfaction").contains(in.kind()) || (in.kind().equals("dissatisfied") && in.reference_event_id()!=null);
        if (needsRef != (in.reference_event_id()!=null) || in.kind().equals("relabel_result") != (in.result_read_id()!=null)
            || (in.kind().equals("followup_satisfaction") ? ((in.rating_id()==null)==(in.satisfaction()==null)) : (in.rating_id()!=null || in.satisfaction()!=null))) throw bad("invalid event linkage");
        if (needsRef) {
            String expected=switch(in.kind()) { case "relabel_requested" -> "dissatisfied"; case "relabel_result" -> "relabel_requested"; default -> "relabel_result"; };
            var prior=db.queryForList("SELECT payload::text AS payload FROM app_service.review_event WHERE id=? AND session_id=? AND kind=?",in.reference_event_id(),reviewId,expected);
            if(prior.isEmpty()) throw bad("reference event does not belong to this review or has wrong kind");
            if(in.result_read_id()!=null) {
                var reads=db.queryForList("""
                    SELECT coalesce(d.record_client_id,r.record_client_id) AS client_id
                      FROM app_service.step_read r JOIN app_service.step_read_draft d ON d.read_id=r.id
                     WHERE r.id=? AND r.user_id=?
                    """,in.result_read_id(),user);
                if(in.result_read_id().equals(sessions.get(0).get("read_id")) || reads.isEmpty()) throw bad("new draft is not owned by this user");
                if(Boolean.TRUE.equals(db.queryForObject("""
                    SELECT EXISTS (SELECT 1 FROM app_service.review_event WHERE session_id=? AND kind='relabel_result'
                      AND result_read_id=? AND client_event_id<>?)
                    """,Boolean.class,reviewId,in.result_read_id(),in.client_event_id()))) throw bad("result draft already used in this review");
                String originalClient=db.queryForObject("""
                    SELECT coalesce(d.record_client_id,r.record_client_id) FROM app_service.step_read r
                      JOIN app_service.step_read_draft d ON d.read_id=r.id WHERE r.id=? AND r.user_id=?
                    """,String.class,sessions.get(0).get("read_id"),user);
                Object nextClient=reads.get(0).get("client_id");
                if(originalClient!=null && nextClient!=null && !originalClient.equals(nextClient)) throw bad("relabel result belongs to a different record identity");
            }
            if(in.rating_id()!=null) {
                if(record==null) throw bad("rating requires a saved record");
                UUID resultRead=UUID.fromString(json.readTree((String)prior.get(0).get("payload")).path("result_read_id").asString());
                if(db.queryForList("SELECT 1 FROM app_service.result_rating WHERE id=? AND user_id=? AND record_id=? AND read_id=?",Integer.class,in.rating_id(),user,record,resultRead).isEmpty())
                    throw bad("rating is not for this relabel result");
            }
        }
        BigDecimal duration=(BigDecimal)sessions.get(0).get("video_duration_s");
        BigDecimal seconds=unionSeconds(in.problem_seconds(),duration);
        Long frames=unionFrames(in.problem_frames(),in.reported_frame_count());
        if (completion && !detached) {
            UUID read=(UUID)sessions.get(0).get("read_id");
            var revs=db.queryForList("SELECT steps::text AS steps FROM app_service.step_revision WHERE record_id=? AND revision=? AND read_id=?",record,in.revision(),read);
            if (revs.isEmpty()) throw bad("revision is not tied to this draft");
            String draft=db.queryForObject("SELECT steps::text FROM app_service.step_read_draft WHERE read_id=?",String.class,read);
            List<Map<String,Object>> original=json.readValue(draft,new TypeReference<List<Map<String,Object>>>(){});
            List<Map<String,Object>> steps=json.readValue((String)revs.get(0).get("steps"),new TypeReference<List<Map<String,Object>>>(){});
            checkReviewSteps(steps,duration);
            if (sameSteps(original,steps) != in.kind().equals("accepted_unchanged")) throw bad("completion does not match draft and revision");
        }
        if(completion && detached) {
            UUID read=(UUID)sessions.get(0).get("read_id");
            String draft=db.queryForObject("SELECT steps::text FROM app_service.step_read_draft WHERE read_id=?",String.class,read);
            List<Map<String,Object>> original=json.readValue(draft,new TypeReference<List<Map<String,Object>>>(){});
            List<Map<String,Object>> supplied=in.accepted_steps();
            if(in.review_revision_id()!=null) {
                var revs=db.queryForList("SELECT steps::text AS steps FROM app_service.review_revision WHERE id=? AND session_id=?",in.review_revision_id(),reviewId);
                if(revs.isEmpty()) throw bad("revision is not tied to this review");
                supplied=json.readValue((String)revs.get(0).get("steps"),new TypeReference<List<Map<String,Object>>>(){});
            }
            if(supplied==null) throw bad("missing steps");
            checkReviewSteps(supplied,duration);
            if(sameSteps(original,supplied) != in.kind().equals("accepted_unchanged")) throw bad("completion does not match draft and revision");
        }
        Map<String,Object> body=new LinkedHashMap<>();
        if(in.revision()!=null) body.put("revision",in.revision());
        if(in.review_revision_id()!=null) body.put("review_revision_id",in.review_revision_id());
        if(in.accepted_steps()!=null) body.put("accepted_steps",in.accepted_steps());
        if(in.problem_seconds()!=null) body.put("problem_seconds",in.problem_seconds());
        if(in.problem_frames()!=null) body.put("problem_frames",in.problem_frames());
        if(in.reported_frame_count()!=null) body.put("reported_frame_count",in.reported_frame_count());
        if(in.comment()!=null) body.put("comment",in.comment());
        if(in.reasons()!=null) body.put("reasons",in.reasons());
        if(in.reference_event_id()!=null) body.put("reference_event_id",in.reference_event_id());
        if(in.result_read_id()!=null) body.put("result_read_id",in.result_read_id());
        if(in.result_read_id()!=null) body.put("video_match","unverified");
        if(in.rating_id()!=null) body.put("rating_id",in.rating_id());
        if(in.satisfaction()!=null) body.put("satisfaction",in.satisfaction());
        String payload=json.writeValueAsString(body);
        if(in.kind().equals("followup_satisfaction") && Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.review_event WHERE session_id=? AND kind='followup_satisfaction'
              AND payload->>'reference_event_id'=? AND client_event_id<>?)
            """,Boolean.class,reviewId,in.reference_event_id().toString(),in.client_event_id())))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"follow-up satisfaction already recorded for this result");
        if(in.kind().equals("dissatisfied") && in.reference_event_id()==null && Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.review_event WHERE session_id=? AND kind IN ('accepted_unchanged','corrected'))
                   AND NOT EXISTS (SELECT 1 FROM app_service.review_event WHERE session_id=? AND client_event_id=?)
            """,Boolean.class,reviewId,reviewId,in.client_event_id())))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"initial review already completed; follow-up is separate");
        if (completion && Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.review_event WHERE session_id=?
              AND kind IN ('accepted_unchanged','corrected') AND client_event_id<>?)
            """,Boolean.class,reviewId,in.client_event_id())))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"review already completed");
        UUID id=UUID.randomUUID();
        int n;
        try {
            n=db.update("INSERT INTO app_service.review_event(id,session_id,client_event_id,kind,payload) VALUES (?,?,?,?,?::jsonb) ON CONFLICT (session_id,client_event_id) DO NOTHING",id,reviewId,in.client_event_id(),in.kind(),payload);
        } catch (org.springframework.dao.DataIntegrityViolationException e) {
            // check_violation from review_event_owner_guard: the input does not match the stored draft or bounds, not a server fault.
            if (e.getMostSpecificCause() instanceof java.sql.SQLException sql && "23514".equals(sql.getSQLState()))
                throw bad("event does not match the stored draft, revision or review bounds");
            throw e;
        }
        var saved=db.queryForMap("SELECT id,kind,payload::text AS payload FROM app_service.review_event WHERE session_id=? AND client_event_id=?",reviewId,in.client_event_id());
        if (!in.kind().equals(saved.get("kind")) || !json.readTree(payload).equals(json.readTree((String)saved.get("payload"))))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"event id already used for different input");
        Map<String,Object> out=new LinkedHashMap<>(); out.put("event_id",saved.get("id")); out.put("duplicate",n==0);
        out.put("problem_seconds_union",seconds); out.put("video_duration_s",duration);
        out.put("reported_problem_frames_union",frames); out.put("reported_frame_count",in.reported_frame_count());
        out.put("frame_ratio",null); // client-reported frame identity/count is not a verified original-frame denominator
        return ResponseEntity.status(n==1?HttpStatus.CREATED:HttpStatus.OK).body(out);
    }
    @GetMapping("/records/{clientId}/reviews/{reviewId}")
    Map<String,Object> get(@Caller.Owner String owner,@PathVariable String clientId,@PathVariable UUID reviewId) throws Exception {
        UUID user=app.userId(owner), record=app.recordId(user,clientId);
        var rows=db.queryForList("SELECT id AS review_id,read_id,video_sha256,video_size_bytes,video_identity_source,video_duration_s,client_observed_at,created_at,previous_review_id FROM app_service.review_session WHERE id=? AND user_id=? AND record_id=?",reviewId,user,record);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var events=db.queryForList("SELECT id AS event_id,client_event_id,kind,payload::text AS payload,received_at FROM app_service.review_event WHERE session_id=? ORDER BY received_at,id",reviewId);
        for(var e:events) e.put("payload",json.readTree((String)e.get("payload")));
        var out=new LinkedHashMap<String,Object>(rows.get(0)); out.put("events",events);
        var revisions=db.queryForList("SELECT id AS review_revision_id,client_revision_id,parent_revision_id,steps::text AS steps,changes::text AS changes,created_at FROM app_service.review_revision WHERE session_id=? ORDER BY created_at,id",reviewId);
        for(var r:revisions) { r.put("steps",json.readTree((String)r.get("steps"))); if(r.get("changes")!=null) r.put("changes",json.readTree((String)r.get("changes"))); }
        out.put("revisions",revisions); out.put("revision_audit_version",1); out.put("timestamp_audit_version",1); return out;
    }
    @GetMapping("/reads/{readId}/reviews/initial")
    Map<String,Object> initial(@Caller.Owner String owner,@PathVariable UUID readId) throws Exception {
        UUID user=app.userId(owner);
        var rows=db.queryForList("SELECT id FROM app_service.review_session WHERE user_id=? AND read_id=? AND previous_review_id IS NULL",user,readId);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return getReading(owner,(UUID)rows.get(0).get("id"));
    }
    @GetMapping("/reviews/{reviewId}")
    Map<String,Object> getReading(@Caller.Owner String owner,@PathVariable UUID reviewId) throws Exception {
        UUID user=app.userId(owner);
        var rows=db.queryForList("SELECT id AS review_id,read_id,video_sha256,video_size_bytes,video_identity_source,video_duration_s,client_observed_at,created_at,previous_review_id FROM app_service.review_session WHERE id=? AND user_id=?",reviewId,user);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var events=db.queryForList("SELECT id AS event_id,client_event_id,kind,payload::text AS payload,received_at FROM app_service.review_event WHERE session_id=? ORDER BY received_at,id",reviewId);
        for(var e:events) e.put("payload",json.readTree((String)e.get("payload")));
        var out=new LinkedHashMap<String,Object>(rows.get(0)); out.put("events",events);
        var revisions=db.queryForList("SELECT id AS review_revision_id,client_revision_id,parent_revision_id,steps::text AS steps,changes::text AS changes,created_at FROM app_service.review_revision WHERE session_id=? ORDER BY created_at,id",reviewId);
        for(var r:revisions) { r.put("steps",json.readTree((String)r.get("steps"))); if(r.get("changes")!=null) r.put("changes",json.readTree((String)r.get("changes"))); }
        out.put("revisions",revisions); out.put("revision_audit_version",1); out.put("timestamp_audit_version",1); return out;
    }
    /** Steps may end at most StepBounds.END_TOLERANCE_S past the video (S15P31E109-841). */
    static void checkReviewSteps(List<Map<String,Object>> steps,BigDecimal duration) {
        RatingApi.checkDraft(steps,duration==null ? Double.MAX_VALUE : duration.doubleValue());
        BigDecimal previous=BigDecimal.ZERO;
        for(var step:steps) {
            BigDecimal start=new BigDecimal(String.valueOf(step.get("start_s"))),end=new BigDecimal(String.valueOf(step.get("end_s")));
            if(start.compareTo(previous.subtract(new BigDecimal("0.000001")))<0 || (duration!=null && end.compareTo(StepBounds.endLimit(duration))>0)) throw bad("steps exceed review video bounds");
            previous=end;
        }
    }
    static boolean sameSteps(List<Map<String,Object>> a,List<Map<String,Object>> b) {
        if(a.size()!=b.size()) return false;
        for(int i=0;i<a.size();i++) {
            var x=a.get(i); var y=b.get(i);
            if(!Objects.equals(x.get("label"),y.get("label")) ||
               !ReadTrailApi.num(x.get("start_s")).equals(ReadTrailApi.num(y.get("start_s"))) ||
               !ReadTrailApi.num(x.get("end_s")).equals(ReadTrailApi.num(y.get("end_s")))) return false;
        }
        return true;
    }
    /** 동작 이름도 전체 전후 스냅샷과 일치해야 한다. */
    static void checkChangeKind(Change c) {
        var a=c.before(); var b=c.after(); boolean valid=false;
        if(c.kind().equals("delete") && a.size()==b.size()+1) {
            for(int i=0;i<a.size();i++) { var copy=new ArrayList<>(a); copy.remove(i); if(sameSteps(copy,b) || handsTimeToNeighbour(a,b,i)) valid=true; }
        } else if(c.kind().equals("split") || c.kind().equals("merge")) {
            var whole=c.kind().equals("split")?a:b; var parts=c.kind().equals("split")?b:a;
            if(parts.size()==whole.size()+1) for(int i=0;i<whole.size();i++) {
                var x=whole.get(i); var y=parts.get(i); var z=parts.get(i+1);
                var collapsed=new ArrayList<>(parts); collapsed.remove(i+1); collapsed.set(i,x);
                if(sameSteps(collapsed,whole) && Objects.equals(x.get("label"),y.get("label")) && (c.kind().equals("merge") || Objects.equals(x.get("label"),z.get("label"))) &&
                    num(x,"start_s").compareTo(num(y,"start_s"))==0 && num(y,"end_s").compareTo(num(z,"start_s"))==0 && num(z,"end_s").compareTo(num(x,"end_s"))==0) valid=true;
            }
        } else if(a.size()==b.size()) {
            int different=0; boolean labelsSame=true, timesSame=true; var changed=new ArrayList<Integer>();
            for(int i=0;i<a.size();i++) {
                if(!sameSteps(List.of(a.get(i)),List.of(b.get(i)))) {different++;changed.add(i);}
                if(!Objects.equals(a.get(i).get("label"),b.get(i).get("label"))) labelsSame=false;
                if(num(a.get(i),"start_s").compareTo(num(b.get(i),"start_s"))!=0 || num(a.get(i),"end_s").compareTo(num(b.get(i),"end_s"))!=0) timesSame=false;
            }
            if(c.kind().equals("label_change")) valid=different==1 && timesSame && !labelsSame;
            if(c.kind().equals("segment_move") && labelsSame) {
                for(int i=0;i<a.size();i++) {
                    var old=a.get(i); var next=b.get(i);
                    var shift=num(next,"start_s").subtract(num(old,"start_s"));
                    if(shift.signum()==0 || shift.compareTo(num(next,"end_s").subtract(num(old,"end_s")))!=0) continue;
                    boolean matches=true;
                    for(int j=0;j<a.size();j++) {
                        if(j==i) continue;
                        var before=a.get(j); var after=b.get(j);
                        if(sameSteps(List.of(before),List.of(after))) continue;
                        if(j==i-1 && num(before,"end_s").compareTo(num(old,"start_s"))==0) {
                            matches &= num(before,"start_s").compareTo(num(after,"start_s"))==0 && num(after,"end_s").compareTo(num(next,"start_s"))==0;
                        } else if(j==i+1 && num(before,"start_s").compareTo(num(old,"end_s"))==0) {
                            matches &= num(before,"end_s").compareTo(num(after,"end_s"))==0 && num(after,"start_s").compareTo(num(next,"end_s"))==0;
                        } else matches &= sameSteps(List.of(before),List.of(after));
                    }
                    if(matches) valid=true;
                }
            }
            if(c.kind().equals("boundary_move") && labelsSame && different==1) {
                int i=changed.get(0); var old=a.get(i); var next=b.get(i);
                valid=(num(old,"start_s").compareTo(num(next,"start_s"))==0) != (num(old,"end_s").compareTo(num(next,"end_s"))==0);
            }
            if(c.kind().equals("boundary_move") && labelsSame && different==2 && changed.get(1)==changed.get(0)+1) {
                int i=changed.get(0); var x=a.get(i); var y=a.get(i+1); var nx=b.get(i); var ny=b.get(i+1);
                valid=num(x,"start_s").compareTo(num(nx,"start_s"))==0 && num(y,"end_s").compareTo(num(ny,"end_s"))==0 &&
                    num(x,"end_s").compareTo(num(y,"start_s"))==0 && num(nx,"end_s").compareTo(num(ny,"start_s"))==0;
            }
        }
        if(!valid) throw bad("change kind does not match snapshots");
    }
    /**
     * S15P31E109-905: 단계 i를 삭제하면서 그 시간을 이웃이 이어받아 빈 구간이 남지 않은 결과인지 확인한다. 앞 단계가 있으면 앞 단계가 끝을 삭제한 단계의 끝까지 늘리고,
     * 첫 단계를 지웠다면 다음 단계가 시작을 삭제한 단계의 시작까지 당긴다. 이름과 나머지 단계는 그대로다. 삭제한 단계의 시간을 통째로 받으므로 두 단계 사이에
     * 이미 있던 빈 구간도 함께 메워지고, 반대쪽 이웃과의 빈 구간은 그대로 남는다. 이웃을 건드리지 않고 시간이 비는 이전 모양은 호출하는 쪽에서 계속 받는다.
     */
    private static boolean handsTimeToNeighbour(List<Map<String,Object>> a,List<Map<String,Object>> b,int i) {
        if(a.size()<2) return false;
        int heir=i>0 ? i-1 : 0;                               // 이어받은 단계가 삭제 뒤 목록(b)에서 서는 자리
        var gone=a.get(i);
        var grown=new LinkedHashMap<String,Object>(a.get(i>0 ? i-1 : 1));
        if(i>0) grown.put("end_s",gone.get("end_s")); else grown.put("start_s",gone.get("start_s"));
        var expected=new ArrayList<>(a); expected.remove(i); expected.set(heir,grown);
        return sameSteps(expected,b);
    }
    private static BigDecimal num(Map<String,Object> step,String key) { return new BigDecimal(String.valueOf(step.get(key))); }
    static BigDecimal unionSeconds(List<SecondsRange> ranges,BigDecimal duration) {
        if(ranges==null) return null;
        if(duration==null) throw bad("duration is unknown");
        var sorted=new ArrayList<>(ranges);
        for(var r:sorted) if(r.start_s().compareTo(r.end_s())>=0 || r.end_s().compareTo(duration)>0) throw bad("seconds range outside video");
        sorted.sort(Comparator.comparing(SecondsRange::start_s));
        BigDecimal sum=BigDecimal.ZERO,start=null,end=null;
        for(var r:sorted) {
            if(start==null) { start=r.start_s(); end=r.end_s(); }
            else if(r.start_s().compareTo(end)<=0) { if(r.end_s().compareTo(end)>0) end=r.end_s(); }
            else { sum=sum.add(end.subtract(start)); start=r.start_s(); end=r.end_s(); }
        }
        return start==null ? sum : sum.add(end.subtract(start));
    }
    static Long unionFrames(List<FrameRange> ranges,Long count) {
        if(ranges==null) { if(count!=null) throw bad("frame count without ranges"); return null; }
        if(count==null) throw bad("reported frame count required for frame ranges");
        var sorted=new ArrayList<>(ranges);
        for(var r:sorted) if(r.start_frame()>=r.end_frame() || r.end_frame()>count) throw bad("frame range outside reported count");
        sorted.sort(Comparator.comparing(FrameRange::start_frame));
        long sum=0,start=-1,end=-1;
        for(var r:sorted) {
            if(start<0) {start=r.start_frame(); end=r.end_frame();}
            else if(r.start_frame()<=end) end=Math.max(end,r.end_frame());
            else {sum+=end-start;start=r.start_frame();end=r.end_frame();}
        }
        return start<0 ? sum : sum+end-start;
    }
    private static ResponseStatusException bad(String message) { return new ResponseStatusException(HttpStatus.UNPROCESSABLE_CONTENT,message); }
}
