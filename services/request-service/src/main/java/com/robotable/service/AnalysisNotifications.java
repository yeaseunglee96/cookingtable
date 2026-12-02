package com.robotable.service;

import java.util.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** Owner-bound push registry and durable outbox. Delivery is disabled until an actual provider is configured. */
@Component @DependsOn("serviceMigrations")
final class AnalysisNotifications {
    interface Provider {
        boolean configured();
        String send(String token,String requestId) throws Exception;
        /** S15P31E109-954: kind is "ready" (끝났어요) or "failed" (멈췄어요). Test fakes keep the two-argument form. */
        default String send(String token,String requestId,String kind) throws Exception { return send(token,requestId); }
        ExpoPushProvider.Receipt receipt(String ticketId) throws Exception;
    }
    /** S15P31E109-941: Web Push for the web app on a Home Screen. Accepted means the push service took it. */
    interface WebSender {
        boolean configured();
        void send(String endpoint,String p256dh,String auth,String requestId) throws Exception;
        default void send(String endpoint,String p256dh,String auth,String requestId,String kind) throws Exception { send(endpoint,p256dh,auth,requestId); }
    }
    /**
     * S15P31E109-954: the words of a notice and the web app page its tap opens. "ready" opens the step check (검수) straight away
     * (open=steps; the status screen still asks the server first and opens it only for this account's verified result). "failed" opens
     * the status screen, which says why and offers 다시 시도. No dish, video or result data is put in a notice.
     */
    record Words(String title,String body,String url) {}
    static Words words(String kind,String requestId) {
        String status="/app/analysis-status?requestId="+requestId;
        return "failed".equals(kind)
            ? new Words("분석이 멈췄어요","눌러서 이유를 보고 다시 시도해 주세요.",status)
            : new Words("요리 단계 나누기가 끝났어요","눌러서 나눠진 단계를 확인해 주세요.",status+"&open=steps");
    }
    static final WebSender WEB_DISABLED = new WebSender() {
        public boolean configured() { return false; }
        public void send(String endpoint,String p256dh,String auth,String requestId) { throw new IllegalStateException("web_push_not_configured"); }
    };
    static final Provider DISABLED = new Provider() {
        public boolean configured() { return false; }
        public String send(String token,String requestId) { throw new IllegalStateException("push_provider_not_configured"); }
        public ExpoPushProvider.Receipt receipt(String ticketId) { throw new IllegalStateException("push_provider_not_configured"); }
    };
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private Provider provider=DISABLED;
    private WebSender web=WEB_DISABLED;
    @Value("${service.analysis-push-scheduler-enabled:true}") private boolean schedulerEnabled=true;

    @Autowired AnalysisNotifications(JdbcTemplate db,PlatformTransactionManager manager,ExpoPushProvider expo,WebPushProvider webPush,
                          @Value("${service.analysis-push-enabled:false}") boolean enabled) {
        this.db=db;this.tx=new TransactionTemplate(manager);
        if(enabled) this.provider=expo;
        if(webPush.configured()) this.web=webPush;
    }
    void useProviderForTest(Provider value) { provider=value; }
    void useWebSenderForTest(WebSender value) { web=value; }
    boolean webConfigured() { return web.configured(); }

    /** The token column keeps one active row per subscription, so a web row stores a digest of its endpoint there. */
    static String webToken(String endpoint) {
        try { return "WebPush["+java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(endpoint.getBytes(java.nio.charset.StandardCharsets.UTF_8)))+"]"; }
        catch(java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
    record WebSubscription(String endpoint,String p256dh,String auth) {}

    Map<String,Object> registerWeb(String owner,UUID deviceId,WebSubscription sub) {
        if(owner==null||owner.isBlank()||deviceId==null||sub==null||!WebPushProvider.allowedEndpoint(sub.endpoint())
            ||!WebPushProvider.validKeys(sub.p256dh(),sub.auth())) throw new Problem(400,"invalid_push_device");
        // Without a server key the browser could not have subscribed for us; say so instead of storing a dead row.
        if(!web.configured()) return Map.of("state","not_registered","delivery_configured",false);
        String token=webToken(sub.endpoint());
        return tx.execute(t -> {
            db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,token);
            var existing=db.queryForList("SELECT owner_id,expo_token,platform,web_p256dh,web_auth,revoked_at FROM robotable_service.analysis_push_device WHERE device_id=? FOR UPDATE",deviceId);
            if(!existing.isEmpty() && owner.equals(existing.get(0).get("owner_id")) && token.equals(existing.get(0).get("expo_token"))
                && "web".equals(existing.get(0).get("platform")) && sub.p256dh().equals(existing.get(0).get("web_p256dh"))
                && sub.auth().equals(existing.get(0).get("web_auth")) && existing.get(0).get("revoked_at")==null) {
                db.update("UPDATE robotable_service.analysis_push_device SET expires_at=clock_timestamp()+interval '1 day' WHERE device_id=?",deviceId);
                return Map.<String,Object>of("state","registered","delivery_configured",true);
            }
            db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled' WHERE state='pending' AND device_id IN (SELECT device_id FROM robotable_service.analysis_push_device WHERE device_id=? OR expo_token=?)",deviceId,token);
            db.update("UPDATE robotable_service.analysis_push_device SET revoked_at=clock_timestamp(),generation=generation+1,"+REVOKED_FIELDS+" WHERE expo_token=? AND device_id<>? AND revoked_at IS NULL",token,deviceId);
            db.update("INSERT INTO robotable_service.analysis_push_device(device_id,owner_id,expo_token,platform,web_endpoint,web_p256dh,web_auth) VALUES (?,?,?,'web',?,?,?) "
                +"ON CONFLICT(device_id) DO UPDATE SET owner_id=EXCLUDED.owner_id,expo_token=EXCLUDED.expo_token,platform='web',web_endpoint=EXCLUDED.web_endpoint,web_p256dh=EXCLUDED.web_p256dh,web_auth=EXCLUDED.web_auth,"
                +"generation=analysis_push_device.generation+1,registered_at=clock_timestamp(),expires_at=clock_timestamp()+interval '1 day',revoked_at=NULL",
                deviceId,owner,token,sub.endpoint(),sub.p256dh(),sub.auth());
            return Map.<String,Object>of("state","registered","delivery_configured",true);
        });
    }
    /** A revoked row forgets its token and, for the web, the endpoint, which is itself a send capability. */
    static final String REVOKED_FIELDS="expo_token='revoked:'||device_id::text,web_endpoint=NULL,web_p256dh=NULL,web_auth=NULL";

    Map<String,Object> register(String owner,UUID deviceId,String token,String platform) {
        if(owner==null||owner.isBlank()||deviceId==null||token==null||!token.matches("Expo(nent)?PushToken\\[[A-Za-z0-9_-]{12,200}\\]")
            ||platform==null||!List.of("android","ios").contains(platform)) throw new Problem(400,"invalid_push_device");
        return tx.execute(t -> {
            // A token moving to another installation or account cancels old deliveries first.
            db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,token);
            var existing=db.queryForList("SELECT owner_id,expo_token,platform,revoked_at FROM robotable_service.analysis_push_device WHERE device_id=? FOR UPDATE",deviceId);
            if(!existing.isEmpty() && owner.equals(existing.get(0).get("owner_id")) && token.equals(existing.get(0).get("expo_token"))
                && platform.equals(existing.get(0).get("platform")) && existing.get(0).get("revoked_at")==null) {
                db.update("UPDATE robotable_service.analysis_push_device SET expires_at=clock_timestamp()+interval '1 day' WHERE device_id=?",deviceId);
                return Map.<String,Object>of("state","registered","delivery_configured",provider.configured());
            }
            db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled' WHERE state='pending' AND device_id IN (SELECT device_id FROM robotable_service.analysis_push_device WHERE device_id=? OR expo_token=?)",deviceId,token);
            db.update("UPDATE robotable_service.analysis_push_device SET revoked_at=clock_timestamp(),generation=generation+1,"+REVOKED_FIELDS+" WHERE expo_token=? AND device_id<>? AND revoked_at IS NULL",token,deviceId);
            db.update("INSERT INTO robotable_service.analysis_push_device(device_id,owner_id,expo_token,platform) VALUES (?,?,?,?) "
                +"ON CONFLICT(device_id) DO UPDATE SET owner_id=EXCLUDED.owner_id,expo_token=EXCLUDED.expo_token,platform=EXCLUDED.platform,web_endpoint=NULL,web_p256dh=NULL,web_auth=NULL,generation=analysis_push_device.generation+1,registered_at=clock_timestamp(),expires_at=clock_timestamp()+interval '1 day',revoked_at=NULL",
                deviceId,owner,token,platform);
            return Map.<String,Object>of("state","registered","delivery_configured",provider.configured());
        });
    }
    void revoke(String owner,UUID deviceId) {
        tx.executeWithoutResult(t -> {
            db.update("UPDATE robotable_service.analysis_push_device SET revoked_at=clock_timestamp(),generation=generation+1,"+REVOKED_FIELDS+" WHERE owner_id=? AND device_id=? AND revoked_at IS NULL",owner,deviceId);
            db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled' WHERE state='pending' AND owner_id=? AND device_id=?",owner,deviceId);
        });
    }

    /** Called in the same transaction as Requests.complete, with the validated published artifact. */
    int enqueueVerified(String owner,UUID requestId,Object analysis) {
        if(!verifiedSteps(analysis,requestId)) return 0;
        return tx.execute(t -> {
            var rows=db.queryForList("SELECT owner_id,state FROM robotable_service.request WHERE id=? FOR UPDATE",requestId);
            if(rows.isEmpty()||!owner.equals(rows.get(0).get("owner_id"))) throw new Problem(404,"not_found");
            if(!"succeeded".equals(rows.get(0).get("state"))) throw new Problem(409,"result_not_published");
            // No public API calls this method. Requests.complete supplies the validated bytes it
            // just published. Current bounded-media results do not satisfy the step contract.
            return db.update("INSERT INTO robotable_service.analysis_push_outbox(id,request_id,owner_id,device_id,device_generation) "
                +"SELECT gen_random_uuid(),?,d.owner_id,d.device_id,d.generation FROM robotable_service.analysis_push_device d "
                +"WHERE d.owner_id=? AND d.revoked_at IS NULL AND d.expires_at>clock_timestamp() ON CONFLICT(request_id,device_id,device_generation,kind) DO NOTHING",requestId,owner);
        });
    }
    /**
     * S15P31E109-954: called in the same transaction as Requests.fail, right after the request became failed. The person may have left the
     * app after the upload, so a stopped analysis is told too; the tap opens the status screen with its reason and the retry button.
     * One "멈췄어요" per request and device: a retry that fails again does not notify twice, and a retry that succeeds still sends "끝났어요".
     */
    int enqueueFailed(String owner,UUID requestId) {
        return db.update("INSERT INTO robotable_service.analysis_push_outbox(id,request_id,owner_id,device_id,device_generation,kind) "
            +"SELECT gen_random_uuid(),r.id,d.owner_id,d.device_id,d.generation,'failed' FROM robotable_service.request r "
            +"JOIN robotable_service.analysis_push_device d ON d.owner_id=r.owner_id "
            +"WHERE r.id=? AND r.owner_id=? AND r.state='failed' AND r.result_kind='recipe-steps-v1' AND d.revoked_at IS NULL AND d.expires_at>clock_timestamp() "
            +"ON CONFLICT(request_id,device_id,device_generation,kind) DO NOTHING",requestId,owner);
    }
    static boolean verifiedSteps(Object value,UUID requestId) {
        if(!(value instanceof Map<?,?> a))return false;
        try {
            return requestId.equals(UUID.fromString(String.valueOf(a.get("source_request_id"))))
                && UUID.fromString(String.valueOf(a.get("read_id")))!=null
                && a.get("analyzer") instanceof String name && !name.isBlank()
                && a.get("steps") instanceof List<?> steps && !steps.isEmpty();
        } catch(IllegalArgumentException e) { return false; }
    }

    @Scheduled(fixedDelayString="${service.analysis-push-poll-ms:5000}")
    void tick() {
        if(!schedulerEnabled) return;
        if(provider.configured()||web.configured()) deliverOne();
        if(provider.configured()) checkReceiptOne();
    }
    boolean deliverOne() {
        boolean phones=provider.configured(), browsers=web.configured();
        if(!phones&&!browsers) return false;
        // Persist a no-replay hold before crossing the HTTP boundary. If the process dies
        // after Expo accepts the request, another poller cannot submit it again.
        UUID claimed=tx.execute(t -> {
            // S15P31E109-941: only rows whose sender is switched on; the other kind waits for its own sender.
            var due=db.queryForList("SELECT o.id FROM robotable_service.analysis_push_outbox o JOIN robotable_service.analysis_push_device d ON d.device_id=o.device_id "
                +"WHERE o.state='pending' AND o.next_attempt_at<=clock_timestamp() AND ((d.platform='web' AND ?) OR (d.platform<>'web' AND ?)) "
                +"ORDER BY o.next_attempt_at,o.id LIMIT 1 FOR UPDATE OF o SKIP LOCKED",browsers,phones);
            if(due.isEmpty()) return null;
            UUID id=(UUID)due.get(0).get("id");
            db.update("UPDATE robotable_service.analysis_push_outbox SET next_attempt_at='infinity'::timestamptz,last_error='submission_unknown' WHERE id=?",id);
            return id;
        });
        if(claimed==null) return false;
        return Boolean.TRUE.equals(tx.execute(t -> {
            var due=db.queryForList("SELECT o.id,o.request_id,o.kind,o.owner_id,o.device_id,o.device_generation,d.expo_token,d.platform,d.web_endpoint,d.web_p256dh,d.web_auth,d.owner_id AS current_owner,d.generation,d.revoked_at,d.expires_at<=clock_timestamp() AS expired "
                +"FROM robotable_service.analysis_push_outbox o JOIN robotable_service.analysis_push_device d ON d.device_id=o.device_id "
                +"WHERE o.id=? AND o.state='pending' FOR UPDATE OF o,d",claimed);
            if(due.isEmpty()) return true;
            var row=due.get(0);UUID id=(UUID)row.get("id");
            if(row.get("revoked_at")!=null || Boolean.TRUE.equals(row.get("expired")) || !row.get("owner_id").equals(row.get("current_owner"))
                || ((Number)row.get("device_generation")).longValue()!=((Number)row.get("generation")).longValue()) {
                db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled' WHERE id=?",id);return true;
            }
            try {
                if("web".equals(row.get("platform"))) {
                    web.send((String)row.get("web_endpoint"),(String)row.get("web_p256dh"),(String)row.get("web_auth"),row.get("request_id").toString(),(String)row.get("kind"));
                    // Web Push has no receipt API: accepted by the push service is as far as the server can see.
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',attempts=attempts+1,receipt_status='web_push_accepted',receipt_checked_at=clock_timestamp(),last_error=NULL WHERE id=?",id);
                    return true;
                }
                String ticket=provider.send((String)row.get("expo_token"),row.get("request_id").toString(),(String)row.get("kind"));
                if(ticket==null||ticket.isBlank()) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.AMBIGUOUS,"ticket_missing");
                db.update("UPDATE robotable_service.analysis_push_outbox SET state='ticket',attempts=attempts+1,expo_ticket_id=?,ticket_at=clock_timestamp(),receipt_next_at=clock_timestamp()+interval '15 minutes',receipt_expires_at=clock_timestamp()+interval '24 hours',last_error=NULL WHERE id=?",ticket,id);
            } catch(ExpoPushProvider.SendFailure e) {
                if(e.kind==ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED) {
                    db.update("UPDATE robotable_service.analysis_push_device SET revoked_at=clock_timestamp(),generation=generation+1,"+REVOKED_FIELDS+" WHERE device_id=? AND owner_id=? AND generation=? AND revoked_at IS NULL",row.get("device_id"),row.get("owner_id"),row.get("device_generation"));
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled',last_error=? WHERE device_id=? AND state='pending'",e.code,row.get("device_id"));
                } else if(e.kind==ExpoPushProvider.FailureKind.RETRYABLE) {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET attempts=attempts+1,next_attempt_at=clock_timestamp()+LEAST(3600,POWER(2,LEAST(attempts,10))) * interval '1 second',last_error=? WHERE id=?",e.code,id);
                } else {
                    // Transport failures may have reached Expo. Expo has no idempotency key, so
                    // automatic replay could duplicate a notification. Hold for operator review.
                    db.update("UPDATE robotable_service.analysis_push_outbox SET attempts=attempts+1,next_attempt_at='infinity'::timestamptz,last_error=? WHERE id=?",e.code,id);
                }
            } catch(Exception e) {
                db.update("UPDATE robotable_service.analysis_push_outbox SET attempts=attempts+1,next_attempt_at='infinity'::timestamptz,last_error='provider_unexpected_failure' WHERE id=?",id);
            }
            return true;
        }));
    }

    /** A receipt request is read-only at Expo, so a crash can safely retry it. */
    boolean checkReceiptOne() {
        if(!provider.configured()) return false;
        return Boolean.TRUE.equals(tx.execute(t -> {
            var due=db.queryForList("SELECT o.id,o.expo_ticket_id,o.device_id,o.device_generation,o.owner_id,d.owner_id AS current_owner,d.generation,d.revoked_at "
                +"FROM robotable_service.analysis_push_outbox o JOIN robotable_service.analysis_push_device d ON d.device_id=o.device_id "
                +"WHERE o.state='ticket' AND (o.receipt_next_at<=clock_timestamp() OR o.receipt_expires_at<=clock_timestamp()) "
                +"ORDER BY o.receipt_next_at,o.id LIMIT 1 FOR UPDATE OF o,d SKIP LOCKED");
            if(due.isEmpty()) return false;
            var row=due.get(0);UUID id=(UUID)row.get("id");
            if(row.get("revoked_at")!=null || !row.get("owner_id").equals(row.get("current_owner"))
                || ((Number)row.get("device_generation")).longValue()!=((Number)row.get("generation")).longValue()) {
                db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status='binding_changed',receipt_checked_at=clock_timestamp() WHERE id=?",id);
                return true;
            }
            if(Boolean.TRUE.equals(db.queryForObject("SELECT receipt_expires_at<=clock_timestamp() FROM robotable_service.analysis_push_outbox WHERE id=?",Boolean.class,id))) {
                db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status='expired',receipt_checked_at=clock_timestamp() WHERE id=?",id);
                return true;
            }
            try {
                var receipt=provider.receipt((String)row.get("expo_ticket_id"));
                if(receipt==null || !receipt.found()) {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET receipt_checked_at=clock_timestamp(),receipt_next_at=clock_timestamp()+interval '15 minutes',last_error='receipt_missing' WHERE id=?",id);
                } else if("ok".equals(receipt.status())) {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status='ok',receipt_checked_at=clock_timestamp(),last_error=NULL WHERE id=?",id);
                } else if("DeviceNotRegistered".equals(receipt.error())) {
                    db.update("UPDATE robotable_service.analysis_push_device SET revoked_at=clock_timestamp(),generation=generation+1,"+REVOKED_FIELDS+" WHERE device_id=? AND owner_id=? AND generation=? AND revoked_at IS NULL",row.get("device_id"),row.get("owner_id"),row.get("device_generation"));
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='cancelled',last_error='DeviceNotRegistered' WHERE device_id=? AND state='pending'",row.get("device_id"));
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status='DeviceNotRegistered',receipt_checked_at=clock_timestamp() WHERE id=?",id);
                } else if("MessageRateExceeded".equals(receipt.error())) {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='pending',expo_ticket_id=NULL,ticket_at=NULL,receipt_next_at=NULL,receipt_expires_at=NULL,receipt_checked_at=clock_timestamp(),next_attempt_at=clock_timestamp()+LEAST(3600,POWER(2,LEAST(attempts,10))) * interval '1 second',last_error='MessageRateExceeded' WHERE id=?",id);
                } else {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status=?,receipt_checked_at=clock_timestamp(),last_error=? WHERE id=?",receipt.error()==null?"error":receipt.error(),receipt.error()==null?"receipt_error":receipt.error(),id);
                }
            } catch(ExpoPushProvider.SendFailure e) {
                if(e.kind==ExpoPushProvider.FailureKind.PERMANENT) {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET state='receipt_terminal',receipt_status=?,receipt_checked_at=clock_timestamp(),last_error=? WHERE id=?",e.code,e.code,id);
                } else {
                    db.update("UPDATE robotable_service.analysis_push_outbox SET receipt_checked_at=clock_timestamp(),receipt_next_at=clock_timestamp()+interval '15 minutes',last_error=? WHERE id=?",e.code,id);
                }
            } catch(Exception e) {
                db.update("UPDATE robotable_service.analysis_push_outbox SET receipt_checked_at=clock_timestamp(),receipt_next_at=clock_timestamp()+interval '15 minutes',last_error='receipt_lookup_failed' WHERE id=?",id);
            }
            return true;
        }));
    }
}
