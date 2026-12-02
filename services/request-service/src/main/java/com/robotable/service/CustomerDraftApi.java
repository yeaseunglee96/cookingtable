package com.robotable.service;

import java.io.IOException;
import java.security.Principal;
import java.util.UUID;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

@RestController
public class CustomerDraftApi {
    final CustomerDrafts drafts;
    CustomerDraftApi(CustomerDrafts drafts){this.drafts=drafts;}
    private <T>T read(HttpServletRequest request,Class<T> type) throws IOException {
        if(request.getContentLengthLong()>16384)throw new Problem(413,"draft_payload_too_large");byte[] raw=request.getInputStream().readNBytes(16385);if(raw.length>16384)throw new Problem(413,"draft_payload_too_large");return ResearchDto.parse(raw,type);
    }
    @PostMapping(value="/api/v1/requests/{id}/contextual-draft-authorizations",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object authorize(Principal owner,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException{return drafts.authorize(owner.getName(),id,key,read(request,CustomerDraftDto.Grant.class));}
    @PostMapping(value="/api/v1/requests/{id}/contextual-draft-authorizations/revoke",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object revoke(Principal owner,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException{return drafts.revoke(owner.getName(),id,key,read(request,CustomerDraftDto.Revoke.class));}
    @PostMapping(value="/api/v1/research/drafts/{id}/publications",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object publish(Principal actor,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException{return drafts.publish(actor.getName(),id,key,read(request,CustomerDraftDto.Publish.class));}
    @GetMapping("/api/v1/requests/{id}/contextual-draft")
    ResponseEntity<byte[]> get(Principal owner,@PathVariable UUID id){byte[] bytes=drafts.read(owner.getName(),id);return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).header("Cache-Control","no-store").header("ETag","\"sha256:"+ArtifactStore.sha(bytes)+"\"").body(bytes);}
}
