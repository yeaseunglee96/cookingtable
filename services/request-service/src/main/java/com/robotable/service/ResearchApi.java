package com.robotable.service;

import java.io.IOException;
import java.security.Principal;
import java.util.UUID;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

/** Bounded metadata endpoints. RESEARCH is neither CUSTOMER, WORKER nor OPS. */
@RestController
public class ResearchApi {
    final ResearchRegistry research;
    ResearchApi(ResearchRegistry research){this.research=research;}
    private <T>T read(HttpServletRequest request,int limit,Class<T> type) throws IOException {
        if(request.getContentLengthLong()>limit)throw new Problem(413,"research_payload_too_large");byte[] bytes=request.getInputStream().readNBytes(limit+1);
        if(bytes.length>limit)throw new Problem(413,"research_payload_too_large");return ResearchDto.parse(bytes,type);
    }
    @PostMapping(value="/api/v1/research/observations",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object ingest(Principal actor,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException {return research.ingest(actor.getName(),key,read(request,262144,ResearchDto.Ingest.class));}
    @GetMapping("/api/v1/research/campaigns") Object campaigns(Principal actor){return research.campaigns(actor.getName());}
    @GetMapping("/api/v1/research/campaigns/{id}") Object campaign(Principal actor,@PathVariable UUID id){return research.observation(actor.getName(),id,false);}
    @GetMapping("/api/v1/research/campaigns/{id}/runs") Object runs(Principal actor,@PathVariable UUID id){return research.runs(actor.getName(),id);}
    @GetMapping("/api/v1/research/runs/{id}/events") Object events(Principal actor,@PathVariable UUID id){return research.events(actor.getName(),id);}
    @PostMapping(value="/api/v1/research/campaigns/{id}/feedback",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object feedback(Principal actor,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException{return research.feedback(actor.getName(),id,key,read(request,16384,ResearchDto.Feedback.class));}
    @PostMapping(value="/api/v1/research/drafts",consumes=MediaType.APPLICATION_JSON_VALUE)
    Object draft(Principal actor,@RequestHeader("Idempotency-Key") String key,HttpServletRequest request) throws IOException{return research.draft(actor.getName(),key,read(request,1048576,ResearchDto.Draft.class));}
    @GetMapping("/api/v1/research/drafts/{id}") Object draft(Principal actor,@PathVariable UUID id){return research.draft(actor.getName(),id);}
    @GetMapping("/ops/v1/research") Object observe(@RequestParam(required=false) UUID campaign_id){return research.observation(null,campaign_id,true);}
}
