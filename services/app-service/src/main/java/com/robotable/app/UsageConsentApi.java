package com.robotable.app;

import java.util.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

/** Optional public-use choices, never a training consent or a signal of satisfaction. */
@RestController
@RequestMapping("/api/app/v1/me/usage-consents")
class UsageConsentApi {
    static final String VERSION="usage-2026-11-11-v1";
    static final Map<String,String> TEXT=Map.of(
        "testimonial_use","제가 남긴 후기를 IR 자료와 발표에 인용하는 데 사용해도 좋아요. 자료와 발표는 온라인을 포함해 공개될 수 있습니다. 동의하지 않아도 이용할 수 있고 언제든 철회할 수 있습니다. 철회 후 새 활용을 중단하며 이미 공개된 자료의 회수는 별도 확인이 필요합니다. 모델 학습과 데이터 판매는 포함되지 않습니다.",
        "video_use","제가 따로 선택해 보낸 영상과 음성을 IR 자료와 발표에 사용하는 데 동의합니다. 자료와 발표는 온라인을 포함해 공개될 수 있습니다. 영상 전송과 공개는 별도 행동이며 동의만으로 이루어지지 않습니다. 동의하지 않아도 이용할 수 있고 언제든 철회할 수 있습니다. 철회 후 새 활용을 중단하며 이미 공개된 자료의 회수는 별도 확인이 필요합니다. 모델 학습과 데이터 판매는 포함되지 않습니다.");
    private final JdbcTemplate db; private final AppApi app; private final Reward reward;
    @org.springframework.beans.factory.annotation.Value("${app.paper-test.enabled:false}") boolean paperTestEnabled;
    UsageConsentApi(JdbcTemplate db,AppApi app,Reward reward){this.db=db;this.app=app;this.reward=reward;}
    record Input(@NotBlank @Pattern(regexp="[A-Za-z0-9_.:-]{8,64}") String client_event_id,
                 @NotNull @Pattern(regexp="granted|withdrawn") String state,@Size(min=1,max=80) String policy_version) {}
    @GetMapping
    ResponseEntity<Map<String,Object>> current(@Caller.Owner String owner,@RequestParam(required=false) String campaign_id) {
        UUID user=app.userId(owner);List<Map<String,Object>> choices=new ArrayList<>();
        // 종이 모집 근거는 개인의 공개 활용 동의와 별개다. 활성화된 종이 모집의 설명만 표시한다.
        boolean paperRecruitment=paperTestEnabled && reward.enabled && campaign_id!=null
            && campaign_id.matches("[A-Za-z0-9_.-]{1,40}") && !db.queryForList("""
                SELECT 1 FROM reward.campaign WHERE id=? AND paper_test AND consent_basis='recruitment_only'
                  AND id=(SELECT id FROM reward.campaign WHERE starts_at<=clock_timestamp()
                    AND ends_at>clock_timestamp() AND spent<budget ORDER BY starts_at DESC LIMIT 1)
                """,campaign_id).isEmpty();
        for(String purpose:List.of("testimonial_use","video_use")) {
            var rows=db.queryForList("SELECT decision,seq,policy_version,received_at FROM app_service.usage_consent_event WHERE user_id=? AND purpose=? ORDER BY seq DESC LIMIT 1",user,purpose);
            Map<String,Object> item=new LinkedHashMap<>();item.put("purpose",purpose);item.put("policy_text",TEXT.get(purpose));
            String state=rows.isEmpty()?"unanswered":(String)rows.get(0).get("decision");
            if("granted".equals(state) && !VERSION.equals(rows.get(0).get("policy_version"))) state="reconfirmation_required";
            item.put("state",state);
            if(paperRecruitment) {
                item.put("consent_evidence_basis","paper_recruitment");
                item.put("consent_evidence_text","모집 때 종이로 받음");
                item.put("individual_confirmation","unknown");
            }
            item.put("last_event",rows.isEmpty()?null:rows.get(0));choices.add(item);
        }
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(Map.of("policy_version",VERSION,"purposes",choices));
    }
    @PostMapping("/{purpose}") @Transactional
    ResponseEntity<Map<String,Object>> decide(@Caller.Owner String owner,@PathVariable String purpose,@Valid @RequestBody Input in) {
        UUID user=app.userId(owner);
        if(!TEXT.containsKey(purpose)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        db.queryForObject("SELECT id FROM app_service.app_user WHERE id=? FOR UPDATE",UUID.class,user);
        var prior=db.queryForList("SELECT id,purpose,decision,presented_policy_version,seq,received_at FROM app_service.usage_consent_event WHERE user_id=? AND client_event_id=?",user,in.client_event_id());
        if(!prior.isEmpty()) {
            var p=prior.get(0);
            if(!purpose.equals(p.get("purpose")) || !in.state().equals(p.get("decision")) || !Objects.equals(in.policy_version(),p.get("presented_policy_version")))
                throw new ResponseStatusException(HttpStatus.CONFLICT,"client event id already used for a different decision");
            return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(answer(p,true));
        }
        // A stale screen may never grant new rights. Withdrawal remains possible without a current policy version.
        if(in.state().equals("granted") && !VERSION.equals(in.policy_version())) throw new ResponseStatusException(HttpStatus.CONFLICT,"policy version changed");
        int seq=db.queryForObject("SELECT coalesce(max(seq),0)+1 FROM app_service.usage_consent_event WHERE user_id=? AND purpose=?",Integer.class,user,purpose);
        UUID id=UUID.randomUUID();
        db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text,presented_policy_version) VALUES (?,?,?,?,?,?,?,?,?)",
            id,user,purpose,seq,in.state(),in.client_event_id(),VERSION,TEXT.get(purpose),in.policy_version());
        return ResponseEntity.status(HttpStatus.CREATED).cacheControl(CacheControl.noStore()).body(answer(db.queryForMap("SELECT id,purpose,decision,seq,received_at FROM app_service.usage_consent_event WHERE id=?",id),false));
    }
    private static Map<String,Object> answer(Map<String,Object> row,boolean duplicate) {
        Map<String,Object> out=new LinkedHashMap<>();out.put("event_id",row.get("id"));out.put("purpose",row.get("purpose"));out.put("state",row.get("decision"));out.put("seq",row.get("seq"));out.put("received_at",row.get("received_at"));out.put("duplicate",duplicate);return out;
    }
}
