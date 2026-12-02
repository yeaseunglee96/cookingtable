package com.robotable.service;

import java.security.Principal;
import java.util.Map;
import java.util.UUID;
import org.springframework.web.bind.annotation.*;

/** Register only the caller's installation. Logout revokes it before the app forgets its token. */
@RestController
@RequestMapping("/api/v1/analysis-notifications")
final class AnalysisNotificationApi {
    private final AnalysisNotifications notifications;
    private final WebPushProvider webPush;
    AnalysisNotificationApi(AnalysisNotifications notifications,WebPushProvider webPush) { this.notifications=notifications;this.webPush=webPush; }
    /** S15P31E109-941: the web app sends its PushSubscription (endpoint + keys) with platform "web" instead of an Expo token. */
    record WebKeys(String p256dh,String auth) {}
    record WebPush(String endpoint,WebKeys keys) {}
    record Device(String expo_token,String platform,WebPush web_push) {}

    @PutMapping("/devices/{deviceId}")
    Map<String,Object> register(Principal actor,@PathVariable UUID deviceId,@RequestBody Device body) {
        if("web".equals(body.platform())) {
            var w=body.web_push();
            if(w==null||w.keys()==null) throw new Problem(400,"invalid_push_device");
            return notifications.registerWeb(actor.getName(),deviceId,new AnalysisNotifications.WebSubscription(w.endpoint(),w.keys().p256dh(),w.keys().auth()));
        }
        return notifications.register(actor.getName(),deviceId,body.expo_token(),body.platform());
    }
    @DeleteMapping("/devices/{deviceId}")
    Map<String,Object> revoke(Principal actor,@PathVariable UUID deviceId) {
        notifications.revoke(actor.getName(),deviceId);
        return Map.of("state","revoked");
    }
    /** The browser needs this server's public VAPID key to subscribe. Empty when Web Push is off on this server. */
    @GetMapping("/web-push-key")
    Map<String,Object> webPushKey() {
        return Map.of("configured",notifications.webConfigured(),"public_key",notifications.webConfigured()?webPush.publicKey():"");
    }
}
