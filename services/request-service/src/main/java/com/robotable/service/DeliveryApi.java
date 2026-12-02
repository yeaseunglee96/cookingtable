package com.robotable.service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.InputStreamResource;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

/**
 * S15P31E109-562: how the app service takes consented cooking videos out of this service for delivery to the partner and
 * how it makes this service delete them (after delivery, or at once when the person withdraws consent).
 *
 * Only the app service calls this, on the same machine: /internal/ is not forwarded by Nginx, and this service listens on
 * 127.0.0.1 only. On top of that every call must carry the shared key (X-Internal-Key = service.internal-key). Without a
 * configured key the whole API is off and answers 404, so a server that did not opt in has no new door.
 * User login tokens never open these routes: the key is the only way in (see ProdJwtSecurity / LocalSecurity).
 *
 * Who may keep a video is decided by the app service (consent, 30 days after delivery). This service only reports what it
 * holds, streams the exact bytes and deletes on request.
 */
@RestController
public class DeliveryApi {
    private final UploadSessions uploads;
    private final Requests requests;
    private final byte[] keyDigest;

    @org.springframework.beans.factory.annotation.Autowired
    DeliveryApi(UploadSessions uploads,Requests requests,@Value("${service.internal-key:}") String key) {
        this.uploads=uploads;this.requests=requests;this.keyDigest=key.isBlank()?null:sha256(key);
    }
    DeliveryApi(UploadSessions uploads,String key) {this(uploads,null,key);}

    private static byte[] sha256(String text) {
        try {return MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));}
        catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }

    /** off -> 404 (the route does not exist); wrong or missing key -> 401. The comparison hashes both sides first, so it takes the same time for any key. */
    private void authorize(String presented) {
        if(keyDigest==null)throw new Problem(404,"not_found");
        if(presented==null||!MessageDigest.isEqual(keyDigest,sha256(presented)))throw new Problem(401,"unauthorized");
    }

    @GetMapping("/internal/v1/delivery/uploads/{id}")
    Object status(@RequestHeader(value="X-Internal-Key",required=false) String key,@PathVariable UUID id) {authorize(key);return uploads.deliveryStatus(id);}

    // Streamed from the numbered parts like the worker input, so a 400MiB video is never held in memory. The size is exact; the receiver re-hashes.
    @GetMapping("/internal/v1/delivery/uploads/{id}/content")
    ResponseEntity<InputStreamResource> content(@RequestHeader(value="X-Internal-Key",required=false) String key,@PathVariable UUID id) {
        authorize(key);
        var source=uploads.deliveryContent(id);
        return ResponseEntity.ok().contentType(MediaType.valueOf("video/mp4")).contentLength(source.size()).header("Cache-Control","no-store")
            .body(new InputStreamResource(source.stream()));
    }

    @DeleteMapping("/internal/v1/delivery/uploads/{id}")
    Object purge(@RequestHeader(value="X-Internal-Key",required=false) String key,@PathVariable UUID id) {authorize(key);return uploads.purge(id);}

    /** The app service independently checks the immutable owner/video/record binding before paid reading. */
    @GetMapping("/internal/v1/delivery/jobs/{id}")
    Object recipeJob(@RequestHeader(value="X-Internal-Key",required=false) String key,@PathVariable UUID id) {
        authorize(key);return requests.recipeJobMetadata(id);
    }
}
