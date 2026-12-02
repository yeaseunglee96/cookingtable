package com.robotable.service;

import org.junit.jupiter.api.*;
import static org.junit.jupiter.api.Assertions.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import org.springframework.transaction.PlatformTransactionManager;

/** Synthetic provider only: no actual phone or external push call. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class AnalysisNotificationsTest {
    final ServiceIntegrationTest h=new ServiceIntegrationTest();
    AnalysisNotifications n;
    @BeforeAll void start() throws Exception {
        h.extra.add("--service.analysis-push-scheduler-enabled=false");
        h.start(); n=h.app.getBean(AnalysisNotifications.class);
    }
    @BeforeEach void resetProvider() {
        n.useProviderForTest(AnalysisNotifications.DISABLED);
        n.useWebSenderForTest(AnalysisNotifications.WEB_DISABLED);
        h.db.update("DELETE FROM robotable_service.analysis_push_outbox");
        h.db.update("DELETE FROM robotable_service.analysis_push_device");
    }
    @AfterAll void stop() throws Exception { h.stop(); }
    String token(int suffix) { return "ExponentPushToken[syntheticToken"+suffix+"1234567890]"; }
    @Test void onlyBoundStepResultsQualifyForCompletionNotice() {
        UUID request=UUID.randomUUID(),read=UUID.randomUUID();
        assertFalse(AnalysisNotifications.verifiedSteps(Map.of("kind","media-analysis-only"),request));
        var draft=Map.of("source_request_id",request.toString(),"read_id",read.toString(),"analyzer","verified-pipeline","steps",List.of(Map.of("label","볶기")));
        assertTrue(AnalysisNotifications.verifiedSteps(draft,request));
        assertFalse(AnalysisNotifications.verifiedSteps(draft,UUID.randomUUID()));
    }
    int syntheticOutbox(UUID request,String owner) {
        return h.db.update("INSERT INTO robotable_service.analysis_push_outbox(id,request_id,owner_id,device_id,device_generation) "
            +"SELECT gen_random_uuid(),?,d.owner_id,d.device_id,d.generation FROM robotable_service.analysis_push_device d "
            +"WHERE d.owner_id=? AND d.revoked_at IS NULL ON CONFLICT(request_id,device_id,device_generation,kind) DO NOTHING",request,owner);
    }

    @Test void missingPlatformReturnsBadRequest() throws Exception {
        UUID device=UUID.randomUUID();
        var response=h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,
            Map.of("expo_token",token(8)));
        assertEquals(400,response.code());
        assertEquals("invalid_push_device",response.body().path("error").path("code").asText());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_device WHERE device_id=?",Integer.class,device));
    }

    @Test void ownerBindingOutboxRetryAndDedup() throws Exception {
        UUID device=UUID.randomUUID(), request=h.create();
        var registered=h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,Map.of("expo_token",token(1),"platform","android"));
        assertEquals(200,registered.code());
        assertFalse(registered.body().get("delivery_configured").asBoolean());
        assertEquals(200,h.http("bob","DELETE","/api/v1/analysis-notifications/devices/"+device,null).code()); // foreign revocation has no effect
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_outbox WHERE request_id=?",Integer.class,request));
        assertFalse(n.deliverOne()); // provider absent: not sent

        h.db.update("UPDATE robotable_service.request SET state='succeeded',published_at=clock_timestamp() WHERE id=?",request);
        assertEquals(0,n.enqueueVerified("alice",request,Map.of("kind","media-analysis-only")));
        assertEquals(1,syntheticOutbox(request,"alice"));
        assertEquals(0,syntheticOutbox(request,"alice"));
        var sent=new ArrayList<String>();
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            int calls=0;
            public boolean configured(){return true;}
            public String send(String destination,String requestId) throws ExpoPushProvider.SendFailure {
                if(calls++==0) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.RETRYABLE,"http_503");
                sent.add(destination+":"+requestId);
                return "ticket-retry";
            }
            public ExpoPushProvider.Receipt receipt(String ticketId) { return new ExpoPushProvider.Receipt(true,"ok",null); }
        });
        assertTrue(n.deliverOne());
        assertEquals("pending",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET next_attempt_at=clock_timestamp() WHERE request_id=?",request);
        assertTrue(n.deliverOne());
        assertEquals(List.of(token(1)+":"+request),sent);
        assertFalse(n.deliverOne());
        assertEquals(2,h.db.queryForObject("SELECT attempts FROM robotable_service.analysis_push_outbox WHERE request_id=?",Integer.class,request));
    }

    @Test void ambiguousSendIsHeldWithoutAutomaticReplay() throws Exception {
        UUID device=UUID.randomUUID(), request=h.create();
        n.register("hold-owner",device,token(3),"android");
        syntheticOutbox(request,"hold-owner");
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId) throws ExpoPushProvider.SendFailure {
                throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.AMBIGUOUS,"transport_unknown");
            }
            public ExpoPushProvider.Receipt receipt(String ticketId) { return new ExpoPushProvider.Receipt(true,"ok",null); }
        });
        assertTrue(n.deliverOne());
        assertEquals("pending",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertEquals("transport_unknown",h.db.queryForObject("SELECT last_error FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        var restarted=new AnalysisNotifications(h.db,h.app.getBean(PlatformTransactionManager.class),h.app.getBean(ExpoPushProvider.class),h.app.getBean(WebPushProvider.class),false);
        restarted.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId){fail("ambiguous send must not replay");return "";}
            public ExpoPushProvider.Receipt receipt(String ticketId){fail("no ticket exists");return null;}
        });
        assertFalse(restarted.deliverOne());
    }

    @Test void unregisteredDeviceIsRevokedAndOtherPendingMessagesCancelled() throws Exception {
        UUID device=UUID.randomUUID(), first=h.create(), second=h.create();
        n.register("dead-owner",device,token(4),"ios");
        syntheticOutbox(first,"dead-owner");syntheticOutbox(second,"dead-owner");
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId) throws ExpoPushProvider.SendFailure {
                throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,"DeviceNotRegistered");
            }
            public ExpoPushProvider.Receipt receipt(String ticketId) { return new ExpoPushProvider.Receipt(true,"ok",null); }
        });
        assertTrue(n.deliverOne());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_device WHERE device_id=? AND revoked_at IS NULL",Integer.class,device));
        assertEquals(2,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_outbox WHERE device_id=? AND state='cancelled'",Integer.class,device));
    }

    @Test void accountSwitchAndRevocationCancelPendingDelivery() throws Exception {
        UUID device=UUID.randomUUID(), first=h.create(), second=h.create();
        n.register("alice",device,token(2),"ios");
        h.db.update("UPDATE robotable_service.request SET state='succeeded',published_at=clock_timestamp() WHERE id IN (?,?)",first,second);
        assertEquals(1,syntheticOutbox(first,"alice"));
        n.register("bob",device,token(2),"ios");
        assertEquals("cancelled",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,first));
        assertEquals(0,syntheticOutbox(second,"alice"));
        n.revoke("alice",device); // old owner cannot revoke the new binding
        assertEquals("bob",h.db.queryForObject("SELECT owner_id FROM robotable_service.analysis_push_device WHERE device_id=? AND revoked_at IS NULL",String.class,device));
        n.revoke("bob",device);
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_device WHERE device_id=? AND revoked_at IS NULL",Integer.class,device));
    }

    @Test void persistedTicketIsRecoveredAndReceiptBecomesTerminal() throws Exception {
        UUID device=UUID.randomUUID(),request=h.create();
        n.register("receipt-owner",device,token(5),"android");
        syntheticOutbox(request,"receipt-owner");
        var result=new AtomicReference<>(new ExpoPushProvider.Receipt(false,"",null));
        var provider=new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId){return "ticket-persisted";}
            public ExpoPushProvider.Receipt receipt(String ticketId){assertEquals("ticket-persisted",ticketId);return result.get();}
        };
        n.useProviderForTest(provider);
        assertTrue(n.deliverOne());
        assertEquals("ticket",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertEquals("ticket-persisted",h.db.queryForObject("SELECT expo_ticket_id FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertFalse(n.checkReceiptOne()); // Expo recommends waiting 15 minutes.
        var restarted=new AnalysisNotifications(h.db,h.app.getBean(PlatformTransactionManager.class),h.app.getBean(ExpoPushProvider.class),h.app.getBean(WebPushProvider.class),false);
        restarted.useProviderForTest(provider);
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET receipt_next_at=clock_timestamp() WHERE request_id=?",request);
        assertTrue(restarted.checkReceiptOne());
        assertEquals("ticket",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        result.set(new ExpoPushProvider.Receipt(true,"ok",null));
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET receipt_next_at=clock_timestamp() WHERE request_id=?",request);
        assertTrue(restarted.checkReceiptOne());
        assertEquals("receipt_terminal",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertEquals("ok",h.db.queryForObject("SELECT receipt_status FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertNull(h.db.queryForObject("SELECT delivered_at FROM robotable_service.analysis_push_outbox WHERE request_id=?",Object.class,request));
    }

    @Test void receiptExpiryAndDeviceRevocationDoNotResend() throws Exception {
        UUID expiredDevice=UUID.randomUUID(),deadDevice=UUID.randomUUID(),expired=h.create(),dead=h.create(),other=h.create();
        n.register("expiry-owner",expiredDevice,token(6),"ios");
        n.register("receipt-dead-owner",deadDevice,token(7),"android");
        syntheticOutbox(expired,"expiry-owner");syntheticOutbox(dead,"receipt-dead-owner");syntheticOutbox(other,"receipt-dead-owner");
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET state='ticket',expo_ticket_id='ticket-expired',ticket_at=clock_timestamp()-interval '25 hours',receipt_next_at=clock_timestamp(),receipt_expires_at=clock_timestamp()-interval '1 hour' WHERE request_id=?",expired);
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET state='ticket',expo_ticket_id='ticket-dead',ticket_at=clock_timestamp()-interval '20 minutes',receipt_next_at=clock_timestamp(),receipt_expires_at=clock_timestamp()+interval '23 hours' WHERE request_id=?",dead);
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId){fail("receipt check must not resend");return "";}
            public ExpoPushProvider.Receipt receipt(String ticketId){return new ExpoPushProvider.Receipt(true,"error","DeviceNotRegistered");}
        });
        assertTrue(n.checkReceiptOne());
        assertEquals("expired",h.db.queryForObject("SELECT receipt_status FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,expired));
        assertTrue(n.checkReceiptOne());
        assertEquals("DeviceNotRegistered",h.db.queryForObject("SELECT receipt_status FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,dead));
        assertEquals("cancelled",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,other));
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_device WHERE device_id=? AND revoked_at IS NULL",Integer.class,deadDevice));
        assertFalse(n.checkReceiptOne());
    }

    @Test void explicitRateLimitReceiptSchedulesNewSend() throws Exception {
        UUID device=UUID.randomUUID(),request=h.create();
        n.register("rate-owner",device,token(8),"android");
        syntheticOutbox(request,"rate-owner");
        h.db.update("UPDATE robotable_service.analysis_push_outbox SET state='ticket',expo_ticket_id='ticket-rate',ticket_at=clock_timestamp()-interval '20 minutes',receipt_next_at=clock_timestamp(),receipt_expires_at=clock_timestamp()+interval '23 hours' WHERE request_id=?",request);
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId){fail("receipt lookup only");return "";}
            public ExpoPushProvider.Receipt receipt(String ticketId){return new ExpoPushProvider.Receipt(true,"error","MessageRateExceeded");}
        });
        assertTrue(n.checkReceiptOne());
        assertEquals("pending",h.db.queryForObject("SELECT state FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertNull(h.db.queryForObject("SELECT expo_ticket_id FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertFalse(n.deliverOne()); // backoff prevents immediate replay.
    }

    @Test void v11AcceptsLegacySentStateDuringRollingUpgrade() throws Exception {
        UUID device=UUID.randomUUID(),request=h.create();
        n.register("legacy-owner",device,token(9),"android");
        assertEquals(1,syntheticOutbox(request,"legacy-owner"));
        // A V10 process can finish an already claimed outbox row after V11 migrated.
        assertEquals(1,h.db.update("UPDATE robotable_service.analysis_push_outbox SET state='sent',attempts=attempts+1,delivered_at=clock_timestamp() WHERE request_id=?",request));
        assertNull(h.db.queryForObject("SELECT expo_ticket_id FROM robotable_service.analysis_push_outbox WHERE request_id=?",String.class,request));
        assertFalse(n.checkReceiptOne()); // No ticket means no receipt assertion.
    }

    // ---- S15P31E109-941: Web Push for the web app on an iPhone Home Screen ----
    static Map<String,Object> webBody(String endpoint) throws Exception {
        var g=java.security.KeyPairGenerator.getInstance("EC");g.initialize(new java.security.spec.ECGenParameterSpec("secp256r1"));
        String key=WebPushProviderTest.B64.encodeToString(WebPushProvider.rawPublic((java.security.interfaces.ECPublicKey)g.generateKeyPair().getPublic()));
        return Map.of("platform","web","web_push",Map.of("endpoint",endpoint,"keys",Map.of("p256dh",key,"auth",WebPushProviderTest.B64.encodeToString(new byte[16]))));
    }
    static final class FakeWeb implements AnalysisNotifications.WebSender {
        final List<String> sent=new ArrayList<>();
        ExpoPushProvider.SendFailure next;
        public boolean configured() { return true; }
        public void send(String endpoint,String p256dh,String auth,String requestId) throws ExpoPushProvider.SendFailure {
            if(next!=null) { var e=next;next=null;throw e; }
            sent.add(endpoint+":"+requestId);
        }
    }

    @Test void webSubscriptionIsCheckedAndNeedsAServerKey() throws Exception {
        UUID device=UUID.randomUUID();
        String apple="https://web.push.apple.com/QGuQyavXutnMHsynthetic1";
        // Server without VAPID keys: nothing stored, and the app is told delivery is off.
        var off=h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,webBody(apple));
        assertEquals(200,off.code());
        assertEquals("not_registered",off.body().path("state").asText());
        assertFalse(off.body().path("delivery_configured").asBoolean());
        var key=h.http("alice","GET","/api/v1/analysis-notifications/web-push-key",null);
        assertEquals(200,key.code());
        assertFalse(key.body().path("configured").asBoolean());
        assertEquals("",key.body().path("public_key").asText());

        n.useWebSenderForTest(new FakeWeb());
        assertEquals(400,h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,webBody("https://push.example.org/x")).code());
        assertEquals(400,h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,Map.of("platform","web")).code());
        var bad=new HashMap<String,Object>(webBody(apple));
        bad.put("web_push",Map.of("endpoint",apple,"keys",Map.of("p256dh","AAAA","auth","AAAA")));
        assertEquals(400,h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,bad).code());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_device",Integer.class));

        var ok=h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+device,webBody(apple));
        assertEquals(200,ok.code());
        assertEquals("registered",ok.body().path("state").asText());
        assertTrue(ok.body().path("delivery_configured").asBoolean());
        var row=h.db.queryForMap("SELECT platform,expo_token,web_endpoint FROM robotable_service.analysis_push_device WHERE device_id=?",device);
        assertEquals("web",row.get("platform"));
        assertEquals(AnalysisNotifications.webToken(apple),row.get("expo_token"));
        assertTrue(((String)row.get("expo_token")).matches("WebPush\\[[0-9a-f]{64}\\]"));
        assertEquals(apple,row.get("web_endpoint"));

        // The same browser subscription signing in as another account moves; the old row forgets the endpoint.
        UUID other=UUID.randomUUID();
        assertEquals(200,h.http("bob","PUT","/api/v1/analysis-notifications/devices/"+other,webBody(apple)).code());
        var old=h.db.queryForMap("SELECT revoked_at,web_endpoint,web_p256dh,web_auth,expo_token FROM robotable_service.analysis_push_device WHERE device_id=?",device);
        assertNotNull(old.get("revoked_at"));
        assertNull(old.get("web_endpoint"));assertNull(old.get("web_p256dh"));assertNull(old.get("web_auth"));
        assertEquals("revoked:"+device,old.get("expo_token"));
        // Logout revocation clears the endpoint too.
        assertEquals(200,h.http("bob","DELETE","/api/v1/analysis-notifications/devices/"+other,null).code());
        assertNull(h.db.queryForObject("SELECT web_endpoint FROM robotable_service.analysis_push_device WHERE device_id=?",String.class,other));
    }

    @Test void webRowsGoToWebSenderAndPhoneRowsWaitForTheirOwn() throws Exception {
        var web=new FakeWeb();
        n.useWebSenderForTest(web);
        UUID browser=UUID.randomUUID(),phone=UUID.randomUUID(),request=h.create();
        String apple="https://web.push.apple.com/QGuQyavXutnMHsynthetic2";
        assertEquals(200,h.http("alice","PUT","/api/v1/analysis-notifications/devices/"+browser,webBody(apple)).code());
        n.register("alice",phone,token(21),"ios");
        h.db.update("UPDATE robotable_service.request SET state='succeeded',published_at=clock_timestamp() WHERE id=?",request);
        assertEquals(2,syntheticOutbox(request,"alice"));

        assertTrue(n.deliverOne());
        assertFalse(n.deliverOne()); // Expo is off: the phone row is left pending, not cancelled or held
        assertEquals(List.of(apple+":"+request),web.sent);
        var w=h.db.queryForMap("SELECT state,receipt_status,attempts,last_error FROM robotable_service.analysis_push_outbox WHERE device_id=?",browser);
        assertEquals("receipt_terminal",w.get("state"));
        assertEquals("web_push_accepted",w.get("receipt_status"));
        assertEquals(1,((Number)w.get("attempts")).intValue());
        assertNull(w.get("last_error"));
        var p=h.db.queryForMap("SELECT state,next_attempt_at<=clock_timestamp() AS due FROM robotable_service.analysis_push_outbox WHERE device_id=?",phone);
        assertEquals("pending",p.get("state"));
        assertEquals(Boolean.TRUE,p.get("due"));
        assertFalse(n.checkReceiptOne()); // no Expo receipt is ever asked for a web row
    }

    @Test void goneWebSubscriptionIsRevokedAndRetryableIsBackedOff() throws Exception {
        var web=new FakeWeb();
        n.useWebSenderForTest(web);
        UUID browser=UUID.randomUUID(),first=h.create(),second=h.create();
        assertEquals(200,h.http("bob","PUT","/api/v1/analysis-notifications/devices/"+browser,webBody("https://fcm.googleapis.com/fcm/send/synthetic3")).code());
        h.db.update("UPDATE robotable_service.request SET state='succeeded',published_at=clock_timestamp() WHERE id IN (?,?)",first,second);
        assertEquals(1,syntheticOutbox(first,"bob"));

        web.next=new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.RETRYABLE,"http_503");
        assertTrue(n.deliverOne());
        var r=h.db.queryForMap("SELECT state,attempts,last_error,next_attempt_at>clock_timestamp() AS later FROM robotable_service.analysis_push_outbox WHERE request_id=?",first);
        assertEquals("pending",r.get("state"));assertEquals("http_503",r.get("last_error"));assertEquals(Boolean.TRUE,r.get("later"));
        assertFalse(n.deliverOne());

        h.db.update("UPDATE robotable_service.analysis_push_outbox SET next_attempt_at=clock_timestamp() WHERE request_id=?",first);
        assertEquals(1,syntheticOutbox(second,"bob"));
        web.next=new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,"http_410");
        assertTrue(n.deliverOne());
        assertEquals(0,h.db.queryForObject("SELECT count(*) FROM robotable_service.analysis_push_outbox WHERE state='pending'",Integer.class));
        assertNull(h.db.queryForObject("SELECT web_endpoint FROM robotable_service.analysis_push_device WHERE device_id=?",String.class,browser));
        assertTrue(web.sent.isEmpty());
    }

    /** S15P31E109-954: a stopped analysis is told once per device, and a retry that then succeeds still gets its "끝났어요" */
    @Test void failedAnalysisIsToldOnceAndALaterSuccessStillIs() throws Exception {
        UUID phone=UUID.randomUUID(),request=h.create();
        n.register("alice",phone,token(31),"android");
        h.db.update("UPDATE robotable_service.request SET result_kind='recipe-steps-v1',record_client_id='record-1' WHERE id=?",request);
        assertEquals(0,n.enqueueFailed("alice",request)); // not failed yet
        h.db.update("UPDATE robotable_service.request SET state='failed',error_code='processing_failed',retryable=true WHERE id=?",request);
        assertEquals(0,n.enqueueFailed("bob",request)); // only the owner's devices
        assertEquals(1,n.enqueueFailed("alice",request));
        assertEquals(0,n.enqueueFailed("alice",request)); // a second failure after a retry does not notify again
        var sent=new ArrayList<String>();
        n.useProviderForTest(new AnalysisNotifications.Provider() {
            public boolean configured(){return true;}
            public String send(String destination,String requestId){fail("the kind must be passed on");return "";}
            public String send(String destination,String requestId,String kind){sent.add(kind+":"+requestId);return "ticket-"+kind;}
            public ExpoPushProvider.Receipt receipt(String ticketId){return new ExpoPushProvider.Receipt(true,"ok",null);}
        });
        assertTrue(n.deliverOne());
        h.db.update("UPDATE robotable_service.request SET state='succeeded',published_at=clock_timestamp() WHERE id=?",request);
        assertEquals(1,syntheticOutbox(request,"alice")); // the ready notice is another row, not a conflict with the failed one
        assertTrue(n.deliverOne());
        assertEquals(List.of("failed:"+request,"ready:"+request),sent);
        assertEquals(List.of("failed","ready"),h.db.queryForList("SELECT kind FROM robotable_service.analysis_push_outbox WHERE request_id=? ORDER BY kind",String.class,request));
    }
    @Test void failedNoticeSkipsOtherResultKinds() throws Exception {
        UUID phone=UUID.randomUUID(),request=h.create();
        n.register("alice",phone,token(32),"android");
        h.db.update("UPDATE robotable_service.request SET state='failed',error_code='processing_failed' WHERE id=?",request);
        assertEquals(0,n.enqueueFailed("alice",request)); // media-analysis-only requests are not followed by the app
    }
    @Test void noticeWordsOpenStepsOnlyWhenReady() {
        UUID id=UUID.randomUUID();
        var ready=AnalysisNotifications.words("ready",id.toString());
        assertEquals("/app/analysis-status?requestId="+id+"&open=steps",ready.url());
        var failed=AnalysisNotifications.words("failed",id.toString());
        assertEquals("/app/analysis-status?requestId="+id,failed.url());
        assertEquals("분석이 멈췄어요",failed.title());
        // the service worker accepts only /app/ paths made of these characters
        assertTrue(ready.url().matches("^/app/[A-Za-z0-9\\-._~/?=&%]*$"));
    }
    @Test void v14KeepsWebFieldsConsistent() {
        UUID device=UUID.randomUUID();
        // A phone row cannot carry web fields, and an active web row needs all three.
        assertThrows(Exception.class,()->h.db.update("INSERT INTO robotable_service.analysis_push_device(device_id,owner_id,expo_token,platform,web_endpoint) VALUES (?,?,?,?,?)",
            device,"erin",token(31),"android","https://web.push.apple.com/x"));
        assertThrows(Exception.class,()->h.db.update("INSERT INTO robotable_service.analysis_push_device(device_id,owner_id,expo_token,platform,web_endpoint) VALUES (?,?,?,?,?)",
            device,"erin","WebPush[x]","web","https://web.push.apple.com/x"));
        assertThrows(Exception.class,()->h.db.update("INSERT INTO robotable_service.analysis_push_device(device_id,owner_id,expo_token,platform) VALUES (?,?,?,?)",
            device,"erin","x","windows"));
    }
}
