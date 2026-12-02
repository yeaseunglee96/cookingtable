package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.List;
import java.util.Base64;
import java.time.OffsetDateTime;
import java.time.Clock;
import java.time.ZoneId;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.io.*;
import java.security.SecureRandom;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.DeleteMapping;
import tools.jackson.databind.json.JsonMapper;
import org.springframework.transaction.annotation.Transactional;

/** Deletes only application contact details at midnight in Seoul on 2026-12-01. */
@Component
class ParticipationPrivacy {
    private final JdbcTemplate db;
    private final ParticipationContactCrypto crypto;
    ParticipationPrivacy(JdbcTemplate db, ParticipationContactCrypto crypto) { this.db=db; this.crypto=crypto; }

    @Scheduled(initialDelayString="${app.participation.contact-initial-sweep-ms:0}",fixedDelayString="${app.participation.contact-sweep-ms:60000}")
    void eraseDueContacts() {
        if(crypto.expired()) {
            db.update("DELETE FROM app_service.participation_contact");
            crypto.eraseKey();
        }
    }
}

@Configuration
class ParticipationTime {
    @Bean Clock participationClock() { return Clock.system(ZoneId.of("Asia/Seoul")); }
}

/** One campaign key lives outside PostgreSQL and its ordinary backup set. */
@Component
class ParticipationContactCrypto {
    record Sealed(byte[] nonce, byte[] ciphertext) {}
    record Details(String name,String phone,String email) {}
    private final Path keyPath;
    private final Clock clock;
    private final SecureRandom random=new SecureRandom();
    ParticipationContactCrypto(@Value("${app.participation.contact-key-file:}") String path,Clock clock) {
        keyPath=path.isBlank()?null:Path.of(path).toAbsolutePath().normalize();this.clock=clock;
    }
    boolean expired() { return !OffsetDateTime.now(clock).isBefore(OffsetDateTime.parse(ParticipationApi.ERASE_AT)); }
    private byte[] key() {
        if(expired() || keyPath==null) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"contact key unavailable");
        try {
            byte[] bytes=Base64.getDecoder().decode(Files.readString(keyPath,StandardCharsets.US_ASCII).strip());
            if(bytes.length!=32) throw new IllegalStateException("contact key length");
            return bytes;
        } catch(IOException | IllegalArgumentException e) { throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"contact key unavailable"); }
    }
    Sealed seal(String campaign,String name,String phone,String email) {
        byte[] nonce=new byte[12];random.nextBytes(nonce);
        try {
            var out=new ByteArrayOutputStream();var data=new DataOutputStream(out);
            data.writeUTF(name);data.writeUTF(phone);data.writeUTF(email);data.flush();
            Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,new SecretKeySpec(key(),"AES"),new GCMParameterSpec(128,nonce));c.updateAAD(campaign.getBytes(StandardCharsets.UTF_8));
            return new Sealed(nonce,c.doFinal(out.toByteArray()));
        } catch(Exception e) { throw new IllegalStateException("contact encryption failed",e); }
    }
    Details open(String campaign,byte[] nonce,byte[] ciphertext) {
        if(expired()) return null;
        try {
            Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,new SecretKeySpec(key(),"AES"),new GCMParameterSpec(128,nonce));c.updateAAD(campaign.getBytes(StandardCharsets.UTF_8));
            var data=new DataInputStream(new ByteArrayInputStream(c.doFinal(ciphertext)));
            return new Details(data.readUTF(),data.readUTF(),data.readUTF());
        } catch(Exception e) { throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"contact unavailable"); }
    }
    void eraseKey() {
        if(keyPath==null) return;
        try { Files.deleteIfExists(keyPath); }
        catch(IOException e) { throw new IllegalStateException("contact key deletion failed",e); }
    }
}

/** Operator-only live view. No applicant details are published as static assets. */
@RestController
@RequestMapping("/api/app/v1/admin/participation")
class ParticipationAdmin {
    private final JdbcTemplate db;
    private final ParticipationContactCrypto crypto;
    private final JsonMapper json=JsonMapper.builder().build();
    private final ParticipationUploads uploads;
    ParticipationAdmin(JdbcTemplate db,ParticipationContactCrypto crypto) { this(db,crypto,new ParticipationUploads("","")); }
    @org.springframework.beans.factory.annotation.Autowired
    ParticipationAdmin(JdbcTemplate db,ParticipationContactCrypto crypto,ParticipationUploads uploads) { this.db=db;this.crypto=crypto;this.uploads=uploads; }

    @GetMapping
    ResponseEntity<Map<String,Object>> overview(@Caller.Admin String admin) throws Exception {
        var campaigns=db.queryForList("SELECT campaign_id,capacity,reserved_count,capacity-reserved_count AS remaining_count FROM app_service.participation_capacity ORDER BY campaign_id");
        var registrations=db.queryForList("""
            SELECT r.id,r.user_id,r.campaign_id,r.created_at,r.planned_video_count,
                   c.nonce,c.ciphertext,
                   s.selected_at,s.selected_by,s.evidence_type AS selection_evidence_type,
                   s.evidence_id AS selection_evidence_id,s.reason AS selection_reason,
                   (SELECT count(*) FROM app_service.participation_record pr WHERE pr.registration_id=r.id) AS linked_count,
                   u.owner_id
              FROM app_service.participation_registration r
              JOIN app_service.app_user u ON u.id=r.user_id
              LEFT JOIN app_service.participation_contact c ON c.registration_id=r.id
              LEFT JOIN app_service.participation_selection s ON s.registration_id=r.id
             ORDER BY r.created_at DESC
            """);
        for(var row:registrations) {
            byte[] nonce=(byte[])row.remove("nonce"),ciphertext=(byte[])row.remove("ciphertext");
            var contact=nonce==null||ciphertext==null?null:crypto.open((String)row.get("campaign_id"),nonce,ciphertext);
            row.put("name",contact==null?null:contact.name());row.put("phone",contact==null?null:contact.phone());row.put("email",contact==null?null:contact.email());
            row.put("privacy_erased",contact==null);row.put("erase_at",ParticipationApi.ERASE_AT);
            // S15P31E109-955: 신청 이후 끝까지 올라온 영상 수(같은 영상은 한 번). 로그인 계정 id는 응답에 싣지 않는다.
            String owner=(String)row.remove("owner_id");
            row.putAll(uploads.summary(owner,ParticipationUploads.since(row.get("created_at"))));
        }
        var records=db.queryForList("""
            SELECT pr.registration_id,r.id AS record_id,r.client_id,r.dish,r.recorded_on,r.request_id,
                   pr.linked_at,sub.id AS submission_id,sub.state AS submission_state,
                   rv.upload_id,rv.sha256 AS video_sha256,rv.finalized_at,rv.purged_at
              FROM app_service.participation_record pr JOIN app_service.record r ON r.id=pr.record_id
              LEFT JOIN reward.submission sub ON sub.record_id=r.id AND sub.campaign_id=(SELECT campaign_id FROM app_service.participation_registration WHERE id=pr.registration_id)
              LEFT JOIN app_service.record_video rv ON rv.record_id=r.id AND rv.purged_at IS NULL
             ORDER BY pr.linked_at
            """);
        var ratings=db.queryForList("""
            SELECT pr.registration_id,rr.record_id,rr.id AS rating_id,rr.rating_schema,rr.score,rr.segment_score,rr.label_score,
                   rr.rated_revision,rr.draft_steps::text AS draft_steps,rr.edits::text AS edits,rr.rated_at,s.steps::text AS final_steps
              FROM app_service.participation_record pr JOIN app_service.result_rating rr ON rr.record_id=pr.record_id
              LEFT JOIN app_service.step_revision s ON s.record_id=rr.record_id AND s.revision=rr.rated_revision
             ORDER BY rr.rated_at
            """);
        var reviews=db.queryForList("""
            SELECT pr.registration_id,pr.record_id,rs.id AS review_id,rs.read_id,rs.created_at,
                   re.kind AS event_kind,re.payload::text AS event_payload,re.received_at AS event_at,
                   rv.steps::text AS corrected_steps,rv.changes::text AS changes,rv.created_at AS corrected_at
              FROM app_service.participation_record pr JOIN app_service.review_session rs ON rs.record_id=pr.record_id
                OR rs.read_id IN (SELECT sr.id FROM app_service.step_read sr JOIN app_service.record r ON r.user_id=sr.user_id AND r.client_id=sr.record_client_id WHERE r.id=pr.record_id)
              LEFT JOIN app_service.review_event re ON re.session_id=rs.id
              LEFT JOIN app_service.review_revision rv ON rv.id=re.linked_revision_id
             ORDER BY rs.created_at,re.received_at
            """);
        for(var row:ratings) for(String field:List.of("draft_steps","edits","final_steps"))
            if(row.get(field)!=null) row.put(field,json.readTree((String)row.get(field)));
        for(var row:reviews) for(String field:List.of("event_payload","corrected_steps","changes"))
            if(row.get(field)!=null) row.put(field,json.readTree((String)row.get(field)));
        var body=new LinkedHashMap<String,Object>();body.put("campaigns",campaigns);body.put("registrations",registrations);body.put("records",records);body.put("ratings",ratings);body.put("reviews",reviews);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
    }

    record SelectionIn(String evidence_type,java.util.UUID evidence_id,String reason) {}
    record CancelIn(String reason) {}
    @PostMapping("/selections/{registrationId}") @Transactional
    ResponseEntity<Map<String,Object>> select(@Caller.Admin String admin,@PathVariable java.util.UUID registrationId,@RequestBody SelectionIn input) {
        if(input==null || input.evidence_id()==null || !("rating".equals(input.evidence_type()) || "review".equals(input.evidence_type())) || input.reason()==null || input.reason().strip().length()<10 || input.reason().length()>1000)
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"selection evidence required");
        var rows=db.queryForList("SELECT campaign_id FROM app_service.participation_registration WHERE id=?",registrationId);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND,"registration missing");
        String campaign=(String)rows.get(0).get("campaign_id");
        db.update("INSERT INTO app_service.participation_capacity(campaign_id) VALUES (?) ON CONFLICT DO NOTHING",campaign);
        db.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id=? FOR UPDATE",Integer.class,campaign);
        var current=db.queryForList("SELECT selected_at,evidence_type,evidence_id,reason FROM app_service.participation_selection WHERE registration_id=?",registrationId);
        if(!current.isEmpty()) {
            var old=current.get(0);
            if(!input.evidence_type().equals(old.get("evidence_type")) || !input.evidence_id().equals(old.get("evidence_id")) || !input.reason().strip().equals(old.get("reason"))) throw new ResponseStatusException(HttpStatus.CONFLICT,"selection differs");
            return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("duplicate",true,"registration_id",registrationId,"selected_at",old.get("selected_at")));
        }
        boolean evidence=Boolean.TRUE.equals(db.queryForObject("""
            SELECT CASE WHEN ?='rating' THEN EXISTS (
                SELECT 1 FROM app_service.participation_record pr JOIN app_service.result_rating x ON x.record_id=pr.record_id
                 WHERE pr.registration_id=? AND x.id=? AND (jsonb_array_length(x.edits)>0 OR x.segment_score IS NOT NULL OR x.label_score IS NOT NULL))
              ELSE EXISTS (
                SELECT 1 FROM app_service.participation_record pr JOIN app_service.review_session rs ON rs.record_id=pr.record_id
                  OR rs.read_id IN (SELECT sr.id FROM app_service.step_read sr JOIN app_service.record r ON r.user_id=sr.user_id AND r.client_id=sr.record_client_id WHERE r.id=pr.record_id)
                  JOIN app_service.review_event e ON e.session_id=rs.id
                 WHERE pr.registration_id=? AND rs.id=? AND e.kind IN ('corrected','followup_satisfaction')) END
            """,Boolean.class,input.evidence_type(),registrationId,input.evidence_id(),registrationId,input.evidence_id()));
        if(!evidence) throw new ResponseStatusException(HttpStatus.CONFLICT,"evidence missing");
        int n=db.queryForObject("SELECT count(*) FROM app_service.participation_selection s JOIN app_service.participation_registration r ON r.id=s.registration_id WHERE r.campaign_id=?",Integer.class,campaign);
        if(n>=5) throw new ResponseStatusException(HttpStatus.CONFLICT,"selection_full");
        var selected=db.queryForMap("INSERT INTO app_service.participation_selection(registration_id,selected_by,evidence_type,evidence_id,reason) VALUES (?,?,?,?,?) RETURNING selected_at",registrationId,admin,input.evidence_type(),input.evidence_id(),input.reason().strip());
        db.update("INSERT INTO app_service.participation_selection_event(registration_id,action,actor,evidence_type,evidence_id,reason) VALUES (?,'selected',?,?,?,?)",registrationId,admin,input.evidence_type(),input.evidence_id(),input.reason().strip());
        return ResponseEntity.status(HttpStatus.CREATED).cacheControl(CacheControl.noStore()).body(Map.of("duplicate",false,"registration_id",registrationId,"selected_at",selected.get("selected_at")));
    }
    @DeleteMapping("/selections/{registrationId}") @Transactional
    ResponseEntity<Map<String,Object>> cancel(@Caller.Admin String admin,@PathVariable java.util.UUID registrationId,@RequestBody CancelIn input) {
        if(input==null || input.reason()==null || input.reason().strip().length()<10 || input.reason().length()>1000) throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"cancellation reason required");
        var rows=db.queryForList("SELECT campaign_id FROM app_service.participation_registration WHERE id=?",registrationId);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND,"registration missing");
        String campaign=(String)rows.get(0).get("campaign_id");
        db.update("INSERT INTO app_service.participation_capacity(campaign_id) VALUES (?) ON CONFLICT DO NOTHING",campaign);
        db.queryForObject("SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id=? FOR UPDATE",Integer.class,campaign);
        int deleted=db.update("DELETE FROM app_service.participation_selection WHERE registration_id=?",registrationId);
        if(deleted==1) db.update("INSERT INTO app_service.participation_selection_event(registration_id,action,actor,reason) VALUES (?,'cancelled',?,?)",registrationId,admin,input.reason().strip());
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("cancelled",deleted==1,"registration_id",registrationId));
    }
}
