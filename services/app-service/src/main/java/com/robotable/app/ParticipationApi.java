package com.robotable.app;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.SQLException;
import java.util.*;
import java.time.OffsetDateTime;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/** Explicitly configured online acknowledgements; never converts paper evidence. */
@RestController
@RequestMapping("/api/app/v1/participation")
class ParticipationApi {
    @Value("${app.participation.enabled:false}") boolean enabled;
    @Value("${app.participation.campaign-id:}") String campaign;
    final JdbcTemplate db; final AppApi app; final ParticipationContactCrypto crypto;
    private final ParticipationUploads uploads;
    ParticipationApi(JdbcTemplate db, AppApi app, ParticipationContactCrypto crypto, ParticipationUploads uploads) { this.db=db; this.app=app; this.crypto=crypto; this.uploads=uploads; }
    UUID ensureUser(String owner) {
        db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?) ON CONFLICT (owner_id) DO NOTHING",UUID.randomUUID(),owner,"참여자"+UUID.randomUUID().toString().replace("-","").substring(0,12));
        return app.userId(owner);
    }
    record Document(String version,List<String> items,String sha256) {}
    record Input(UUID client_event_id, String campaign_id, String document_version, String document_sha256, List<Boolean> checked,
                 String name, String phone, String email, Integer planned_video_count) {}
    record ContactInput(String name, String phone, String email) {}
    record RecordInput(UUID record_id) {}
    static final String ERASE_AT = "2026-12-01T00:00:00+09:00";
    static String sha256(List<String> items) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(JsonMapper.builder().build().writeValueAsBytes(items))); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
    static boolean validContact(String name,String phone,String email) {
        return name!=null && name.strip().matches(".{1,80}")
            && phone!=null && phone.matches("[0-9+() -]{9,24}")
            && phone.replaceAll("[^0-9]","").length()>=9 && phone.replaceAll("[^0-9]","").length()<=15
            && email!=null && email.length()<=254 && email.matches("[^@\\s]+@[^@\\s]+\\.[^@\\s]+");
    }
    Document documentForCampaign() {
        if (!enabled || campaign==null || !campaign.matches("[A-Za-z0-9_.-]{1,40}")) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"participation unavailable");
        var docs=db.query("SELECT version,items FROM app_service.participation_document WHERE campaign_id=? AND active",(rs,n)->{
            try { var items=List.of((String[])rs.getArray("items").getArray()); return new Document(rs.getString("version"),items,sha256(items)); }
            catch(SQLException e) { throw new IllegalStateException(e); }
        },campaign);
        if(docs.size()!=1 || docs.get(0).items().stream().anyMatch(s->s==null || s.isBlank())) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"document unavailable");
        return docs.get(0);
    }
    @GetMapping("/document")
    ResponseEntity<Map<String,Object>> document() {
        var doc=documentForCampaign(); var status=capacity();
        var body=new LinkedHashMap<String,Object>();body.put("campaign_id",campaign);body.put("version",doc.version());body.put("sha256",doc.sha256());body.put("items",doc.items());body.putAll(status);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
    }
    Map<String,Object> capacity() {
        Integer used=db.queryForObject("SELECT coalesce((SELECT reserved_count FROM app_service.participation_capacity WHERE campaign_id=?),0)",Integer.class,campaign);
        int reserved=used==null?0:used;
        boolean deadline=crypto.expired();
        return Map.of("capacity",90,"reserved_count",reserved,"remaining_count",90-reserved,"closed",reserved>=90||deadline,"closed_reason",deadline?"deadline":reserved>=90?"capacity":"none");
    }
    @GetMapping("/me")
    ResponseEntity<Map<String,Object>> mine(@Caller.Owner String owner) {
        var doc=documentForCampaign();
        var ids=db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id=?",UUID.class,owner);
        if(ids.isEmpty()) {
            var empty=new LinkedHashMap<String,Object>(capacity());empty.put("account_id",null);empty.put("current_version",doc.version());empty.put("profile_pending",true);empty.put("pledges",List.of());empty.put("submissions",List.of());empty.put("registration",null);empty.put("planned_video_count",null);empty.put("linked_records",List.of());
            return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(empty);
        }
        UUID user=ids.get(0);
        var rows=db.query("SELECT p.id,p.document_version,p.document_sha256,p.items,p.checked,p.received_at FROM app_service.participation_registration r JOIN app_service.participation_pledge p ON p.registration_id=r.id WHERE r.user_id=? AND r.campaign_id=? ORDER BY p.received_at DESC",(rs,n)->Map.of("id",rs.getObject("id"),"document_version",rs.getString("document_version"),"document_sha256",rs.getString("document_sha256"),"items",List.of((String[])rs.getArray("items").getArray()),"checked",List.of((Boolean[])rs.getArray("checked").getArray()),"received_at",rs.getTimestamp("received_at")),user,campaign);
        var videos=db.queryForList("SELECT id,record_id,state,submitted_at FROM reward.submission WHERE user_id=? AND campaign_id=? ORDER BY submitted_at",user,campaign);
        var registration=db.queryForList("SELECT r.id,r.created_at,r.planned_video_count,c.nonce,c.ciphertext FROM app_service.participation_registration r LEFT JOIN app_service.participation_contact c ON c.registration_id=r.id WHERE r.user_id=? AND r.campaign_id=?",user,campaign);
        if(!registration.isEmpty()) {
            var row=registration.get(0);byte[] nonce=(byte[])row.remove("nonce"),ciphertext=(byte[])row.remove("ciphertext");
            var contact=nonce==null||ciphertext==null?null:crypto.open(campaign,nonce,ciphertext);
            row.put("name",contact==null?null:contact.name());row.put("phone",contact==null?null:contact.phone());row.put("email",contact==null?null:contact.email());
            row.put("privacy_erased",contact==null);row.put("erase_at",ERASE_AT);
        }
        var linked=db.queryForList("""
            SELECT pr.record_id,pr.linked_at,
                   EXISTS (SELECT 1 FROM app_service.record_video v WHERE v.record_id=pr.record_id AND v.purpose='evaluation'
                     AND v.campaign_id=r.campaign_id AND v.finalized_at IS NOT NULL AND v.purged_at IS NULL AND v.superseded_at IS NULL) AS video_finalized,
                   EXISTS (SELECT 1 FROM app_service.participation_media_archive a WHERE a.participation_id=r.id
                     AND a.record_id=pr.record_id AND a.state='verified') AS original_archived
              FROM app_service.participation_record pr JOIN app_service.participation_registration r ON r.id=pr.registration_id
             WHERE r.user_id=? AND r.campaign_id=? ORDER BY pr.linked_at
            """,user,campaign);
        var eligible=db.queryForList("""
            SELECT r.id AS record_id,r.dish,r.recorded_on
              FROM app_service.record r JOIN app_service.participation_registration p ON p.user_id=r.user_id AND p.campaign_id=?
             WHERE r.user_id=? AND r.created_at>=p.created_at
               AND EXISTS (SELECT 1 FROM app_service.record_video v WHERE v.record_id=r.id AND v.purpose='evaluation'
                 AND v.campaign_id=? AND v.superseded_at IS NULL AND v.purged_at IS NULL)
             ORDER BY r.created_at DESC
            """,campaign,user,campaign);
        var body=new LinkedHashMap<String,Object>();body.put("account_id",user);body.put("current_version",doc.version());body.put("profile_pending",false);body.put("pledges",rows);body.put("submissions",videos);body.put("registration",registration.isEmpty()?null:registration.get(0));body.put("planned_video_count",registration.isEmpty()?null:registration.get(0).get("planned_video_count"));body.put("linked_records",linked);body.put("eligible_records",eligible);
        // S15P31E109-955: 신청 이후 끝까지 올라온 영상 수(같은 영상은 한 번). 신청이 없으면 넣지 않는다.
        if(!registration.isEmpty()) body.put("uploads",uploads.summary(owner,ParticipationUploads.since(registration.get(0).get("created_at"))));
        body.putAll(capacity());
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
    }
    @PatchMapping("/me/contact") @Transactional
    ResponseEntity<Map<String,Object>> updateContact(@Caller.Owner String owner,@RequestBody ContactInput input) {
        documentForCampaign();
        if(input==null || !validContact(input.name(),input.phone(),input.email()))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"invalid contact");
        if(crypto.expired()) throw new ResponseStatusException(HttpStatus.GONE,"contact erased");
        var rows=db.queryForList("""
            SELECT r.id,c.nonce,c.ciphertext FROM app_service.participation_registration r
              LEFT JOIN app_service.participation_contact c ON c.registration_id=r.id
             WHERE r.user_id=(SELECT id FROM app_service.app_user WHERE owner_id=?) AND r.campaign_id=? FOR UPDATE OF r
            """,owner,campaign);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND,"registration missing");
        var row=rows.get(0);
        if(row.get("nonce")==null || row.get("ciphertext")==null)
            throw new ResponseStatusException(HttpStatus.GONE,"contact erased");
        // A missing or destroyed key must not be replaced with a new contact record.
        crypto.open(campaign,(byte[])row.get("nonce"),(byte[])row.get("ciphertext"));
        var sealed=crypto.seal(campaign,input.name().strip(),input.phone(),input.email().strip());
        int updated=db.update("UPDATE app_service.participation_contact SET nonce=?,ciphertext=? WHERE registration_id=?",sealed.nonce(),sealed.ciphertext(),row.get("id"));
        if(updated!=1) throw new ResponseStatusException(HttpStatus.GONE,"contact erased");
        var body=new LinkedHashMap<String,Object>();body.put("name",input.name().strip());body.put("phone",input.phone());body.put("email",input.email().strip());body.put("privacy_erased",false);body.put("erase_at",ERASE_AT);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
    }
    @PostMapping("/me") @Transactional
    ResponseEntity<Map<String,Object>> register(@Caller.Owner String owner, @RequestBody Input input) {
        var doc=documentForCampaign();
        if(input==null || input.client_event_id()==null || !campaign.equals(input.campaign_id()) || !doc.version().equals(input.document_version()) || !doc.sha256().equals(input.document_sha256()) || input.checked()==null || input.checked().size()!=doc.items().size() || input.checked().stream().anyMatch(v -> !Boolean.TRUE.equals(v))
            || input.planned_video_count()==null || input.planned_video_count()<1 || input.planned_video_count()>3
            || !validContact(input.name(),input.phone(),input.email()))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"invalid document or choices");
        if(crypto.expired()) throw new ResponseStatusException(HttpStatus.GONE,"registration closed");
        UUID user=ensureUser(owner);
        db.queryForObject("SELECT id FROM app_service.app_user WHERE id=? FOR UPDATE", UUID.class,user);
        var regs=db.queryForList("SELECT id FROM app_service.participation_registration WHERE user_id=? AND campaign_id=?",user,campaign);
        UUID registration=regs.isEmpty()?UUID.randomUUID():(UUID)regs.get(0).get("id");
        if(regs.isEmpty()) {
            db.update("INSERT INTO app_service.participation_registration(id,user_id,campaign_id,planned_video_count) VALUES (?,?,?,?)",registration,user,campaign,input.planned_video_count());
            var sealed=crypto.seal(campaign,input.name().strip(),input.phone(),input.email().strip());
            db.update("INSERT INTO app_service.participation_contact(registration_id,key_id,nonce,ciphertext) VALUES (?,?,?,?)",registration,campaign,sealed.nonce(),sealed.ciphertext());
        }
        var existing=db.queryForList("SELECT id,client_event_id,document_sha256,received_at FROM app_service.participation_pledge WHERE registration_id=? AND document_version=?",registration,doc.version());
        if(!existing.isEmpty()) {
            var row=existing.get(0);
            if(!doc.sha256().equals(row.get("document_sha256")) || !input.client_event_id().equals(row.get("client_event_id"))) throw new ResponseStatusException(HttpStatus.CONFLICT,"already acknowledged or document changed");
            var existingCount=db.queryForObject("SELECT planned_video_count FROM app_service.participation_registration WHERE id=?",Integer.class,registration);
            if(existingCount==null || !existingCount.equals(input.planned_video_count())) throw new ResponseStatusException(HttpStatus.CONFLICT,"reservation changed");
            var saved=db.queryForMap("SELECT nonce,ciphertext FROM app_service.participation_contact WHERE registration_id=?",registration);
            var contact=crypto.open(campaign,(byte[])saved.get("nonce"),(byte[])saved.get("ciphertext"));
            if(contact==null || !contact.name().equals(input.name().strip()) || !contact.phone().equals(input.phone()) || !contact.email().equals(input.email().strip())) throw new ResponseStatusException(HttpStatus.CONFLICT,"contact changed");
            var body=new LinkedHashMap<String,Object>(capacity());body.put("duplicate",true);body.put("id",row.get("id"));body.put("received_at",row.get("received_at"));body.put("planned_video_count",existingCount);
            return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
        }
        if(!regs.isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT,"registration already exists");
        if(!db.queryForList("SELECT 1 FROM app_service.participation_pledge WHERE registration_id=? AND client_event_id=?",Integer.class,registration,input.client_event_id()).isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT,"event id already used");
        UUID id=UUID.randomUUID();
        var rows=db.queryForList("INSERT INTO app_service.participation_pledge(id,registration_id,document_version,document_sha256,items,checked,client_event_id) VALUES (?,?,?,?,?::text[],?::boolean[],?) RETURNING received_at",id,registration,doc.version(),doc.sha256(),doc.items().toArray(String[]::new),input.checked().toArray(Boolean[]::new),input.client_event_id());
        db.update("INSERT INTO app_service.participation_capacity(campaign_id) VALUES (?) ON CONFLICT DO NOTHING",campaign);
        var updated=db.queryForList("UPDATE app_service.participation_capacity SET reserved_count=reserved_count+? WHERE campaign_id=? AND reserved_count+?<=capacity RETURNING reserved_count",input.planned_video_count(),campaign,input.planned_video_count());
        if(updated.isEmpty()) throw new ResponseStatusException(HttpStatus.CONFLICT,"capacity_exhausted");
        db.update("""
            INSERT INTO app_service.participation_research_event(participation_id,source_table,source_id,payload)
            VALUES (?,'participation_registration',?,jsonb_build_object('campaign_id',?::text,'planned_video_count',?::int,'document_version',?::text,'document_sha256',?::text,'checked',?::boolean[],'received_at',?::timestamptz))
            """,registration,registration.toString(),campaign,input.planned_video_count(),doc.version(),doc.sha256(),input.checked().toArray(Boolean[]::new),rows.get(0).get("received_at"));
        var body=new LinkedHashMap<String,Object>(capacity());body.put("duplicate",false);body.put("id",id);body.put("received_at",rows.get(0).get("received_at"));body.put("planned_video_count",input.planned_video_count());
        return ResponseEntity.status(HttpStatus.CREATED).cacheControl(CacheControl.noStore()).body(body);
    }
    /**
     * The participant cancels their own registration before any video is attached to it.
     * Contact, registration and pledge rows go (contact and pledge by cascade); the reserved videos
     * return to the campaign pool. Only a contact-free "cancelled" research event stays, keyed by the
     * random registration id. The app account is untouched. Lock order matches register() and linkRecord():
     * account row, then registration row, then the capacity row.
     */
    @DeleteMapping("/me") @Transactional
    ResponseEntity<Map<String,Object>> cancelRegistration(@Caller.Owner String owner) {
        documentForCampaign();
        var users=db.queryForList("SELECT id FROM app_service.app_user WHERE owner_id=? FOR UPDATE",UUID.class,owner);
        if(users.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND,"registration missing");
        UUID user=users.get(0);
        var regs=db.queryForList("SELECT id,planned_video_count FROM app_service.participation_registration WHERE user_id=? AND campaign_id=? FOR UPDATE",user,campaign);
        if(regs.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND,"registration missing");
        UUID registration=(UUID)regs.get(0).get("id");
        int planned=regs.get(0).get("planned_video_count")==null?0:(Integer)regs.get(0).get("planned_video_count");
        boolean linked=Boolean.TRUE.equals(db.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM app_service.participation_record WHERE registration_id=?)
                OR EXISTS (SELECT 1 FROM reward.submission WHERE user_id=? AND campaign_id=?)
            """,Boolean.class,registration,user,campaign));
        if(linked) throw new ResponseStatusException(HttpStatus.CONFLICT,"videos_linked");
        db.update("INSERT INTO app_service.participation_capacity(campaign_id) VALUES (?) ON CONFLICT DO NOTHING",campaign);
        db.update("UPDATE app_service.participation_capacity SET reserved_count=greatest(reserved_count-?,0) WHERE campaign_id=?",planned,campaign);
        db.update("""
            INSERT INTO app_service.participation_research_event(participation_id,source_table,source_id,payload)
            VALUES (?,'participation_cancellation',?,jsonb_build_object('campaign_id',?::text,'planned_video_count',?::int,'cancelled_at',clock_timestamp()))
            """,registration,registration.toString(),campaign,planned);
        db.update("DELETE FROM app_service.participation_registration WHERE id=?",registration);
        var body=new LinkedHashMap<String,Object>(capacity());body.put("cancelled",true);body.put("released_video_count",planned);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
    }
    @PostMapping("/me/records") @Transactional
    ResponseEntity<Map<String,Object>> linkRecord(@Caller.Owner String owner,@RequestBody RecordInput input) {
        documentForCampaign(); UUID user=app.userId(owner);
        if(input==null || input.record_id()==null) throw new ResponseStatusException(HttpStatus.BAD_REQUEST,"record required");
        var regs=db.queryForList("SELECT id,planned_video_count FROM app_service.participation_registration WHERE user_id=? AND campaign_id=? FOR UPDATE",user,campaign);
        if(regs.isEmpty() || regs.get(0).get("planned_video_count")==null) throw new ResponseStatusException(HttpStatus.CONFLICT,"registration required");
        UUID registration=(UUID)regs.get(0).get("id");
        if(!db.queryForList("SELECT 1 FROM app_service.record r JOIN app_service.participation_registration p ON p.id=? WHERE r.id=? AND r.user_id=? AND r.created_at>=p.created_at FOR UPDATE OF r",Integer.class,registration,input.record_id(),user).isEmpty()) {
            int n=db.queryForObject("SELECT count(*) FROM app_service.participation_record WHERE registration_id=?",Integer.class,registration);
            if(db.queryForObject("SELECT EXISTS (SELECT 1 FROM app_service.participation_record WHERE registration_id=? AND record_id=?)",Boolean.class,registration,input.record_id()))
                return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("duplicate",true,"record_id",input.record_id(),"linked_count",n));
            if(n >= (Integer)regs.get(0).get("planned_video_count")) throw new ResponseStatusException(HttpStatus.CONFLICT,"planned_count_reached");
            db.update("INSERT INTO app_service.participation_record(registration_id,record_id) VALUES (?,?)",registration,input.record_id());
            db.queryForObject("SELECT app_service.participation_backfill(?,?)",Object.class,registration,input.record_id());
            return ResponseEntity.status(HttpStatus.CREATED).cacheControl(CacheControl.noStore()).body(Map.of("duplicate",false,"record_id",input.record_id(),"linked_count",n+1));
        }
        throw new ResponseStatusException(HttpStatus.NOT_FOUND,"record not owned");
    }
}
