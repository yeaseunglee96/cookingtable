package com.robotable.service;

import java.io.IOException;
import java.util.*;
import java.security.Principal;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

@RestController
public class Api {
    private final Requests requests;
    private final int maxBytes;
    private final MediaInputs inputs;
    private final LocalMediaSupervisor supervisor;
    private final ArtifactStore storage;
    private final CustomerDrafts drafts;
    private final UploadSessions uploads;
    private final RecipeJobSupervisor recipeSupervisor;
    private final RecipeProcessClient recipeProcessor;
    private final int verifiedRecipeSeconds;
    Api(Requests requests,MediaInputs inputs,LocalMediaSupervisor supervisor,RecipeJobSupervisor recipeSupervisor,RecipeProcessClient recipeProcessor,ArtifactStore storage,CustomerDrafts drafts,UploadSessions uploads,@Value("${service.max-artifact-bytes}") int maxBytes,
        @Value("${service.recipe-verified-max-duration-seconds:0}") int verifiedRecipeSeconds) {this.requests=requests;this.inputs=inputs;this.supervisor=supervisor;this.recipeSupervisor=recipeSupervisor;this.recipeProcessor=recipeProcessor;this.storage=storage;this.drafts=drafts;this.uploads=uploads;this.maxBytes=maxBytes;this.verifiedRecipeSeconds=verifiedRecipeSeconds;}
    public record Submit(@NotBlank String input_ref,String result_kind,String record_client_id) {}
    public record Finish(UUID artifact_id) {}
    public record FinalizeInput(String expected_sha256,long expected_size_bytes) {}
    public record CreateUpload(Long size_bytes,String sha256) {}
    public record Next(UUID worker_instance_id) {}
    public record Progress(String stage,Long completed_units,Long total_units,String unit,Double process_wall_s) {}
    @GetMapping("/api/healthz") Map<String,Object> health() {
        var metadata=storage.status();return Map.of("status","ready".equals(metadata.get("status"))?"ok":"degraded","adapter_mode","local-media","live_worker_connected",requests.workerConnected(),"model_connected",false,"worker_orchestration",supervisor.publicStatus(),"artifact_storage",metadata);
    }
    @GetMapping("/api/v1/capabilities") Map<String,Object> capabilities() {
        var result=new LinkedHashMap<String,Object>(Map.of("capabilities_version","local-media-v1","adapter_mode","local-media",
            "accepted_input_modes",List.of("local_file","fixture_reference"),"accepted_input_refs",List.of("fixture:sample-v1","fixture:sample-v2"),
            "supported_actions",List.of("cancel","retry"),"upload_enabled",true,"live_worker_connected",requests.workerConnected(),
            "media_limits",MediaInputs.limits(),"result_kind","media-analysis-only"));result.put("worker_orchestration",supervisor.publicStatus());result.put("contextual_draft_publication_enabled",true);result.put("contextual_draft_authorization_revocation_enabled",true);result.put("resumable_upload",uploads.limits());
        int verified=recipeSupervisor.available()?recipeProcessor.verifiedMaxDuration(verifiedRecipeSeconds):0;
        result.put("recipe_steps_verified_max_duration_s",verified);result.put("recipe_steps_available",verified>=600);return result;
    }
    @PostMapping(value="/api/v1/inputs",consumes=MediaType.MULTIPART_FORM_DATA_VALUE)
    ResponseEntity<?> upload(Principal actor,@RequestPart("file") org.springframework.web.multipart.MultipartFile file) {return ResponseEntity.status(201).body(inputs.upload(actor.getName(),file));}
    @GetMapping("/api/v1/inputs/{id}") Object inputStatus(Principal actor,@PathVariable UUID id){return inputs.status(actor.getName(),id);}
    @PostMapping("/api/v1/inputs/{id}/finalize") Object finalizeInput(Principal actor,@PathVariable UUID id,@RequestBody FinalizeInput body){return inputs.finalizeInput(actor.getName(),id,body.expected_sha256,body.expected_size_bytes);}
    // S15P31E109-280 numbered-part resumable upload. Finalize returns the same media:<uuid> input_ref used below.
    @PostMapping("/api/v1/uploads") ResponseEntity<?> createUpload(Principal actor,@RequestBody CreateUpload body) {return ResponseEntity.status(201).body(uploads.create(actor.getName(),body.size_bytes,body.sha256));}
    @PutMapping("/api/v1/uploads/{id}/parts/{index}") ResponseEntity<?> putPart(Principal actor,@PathVariable UUID id,@PathVariable int index,
            @RequestHeader("X-Part-Sha256") String sha,HttpServletRequest request) throws IOException {
        var stored=uploads.putPart(actor.getName(),id,index,sha,request.getContentType(),request.getInputStream());
        return ResponseEntity.status(stored.created()?201:200).body(stored.body());
    }
    @GetMapping("/api/v1/uploads/{id}") Object uploadStatus(Principal actor,@PathVariable UUID id){return uploads.status(actor.getName(),id);}
    // S15P31E109-869: the owner empties an unfinished upload (finalized ones are refused with 409)
    @DeleteMapping("/api/v1/uploads/{id}") Object abandonUpload(Principal actor,@PathVariable UUID id){return uploads.abandon(actor.getName(),id);}
    @PostMapping("/api/v1/uploads/{id}/finalize") Object finalizeUpload(Principal actor,@PathVariable UUID id){return uploads.finalizeUpload(actor.getName(),id);}
    @PostMapping("/api/v1/requests") ResponseEntity<?> create(Principal actor,@RequestHeader("Idempotency-Key") String key,@Valid @RequestBody Submit body) {
        return ResponseEntity.status(201).body(requests.create(actor.getName(),key,body.input_ref,body.result_kind,body.record_client_id));
    }
    @GetMapping("/api/v1/requests/{id}") Map<String,Object> status(Principal actor,@PathVariable UUID id) {return requests.status(actor.getName(),id);}
    @GetMapping("/api/v1/requests/{id}/result") Object result(Principal actor,@PathVariable UUID id) {
        var status=requests.status(actor.getName(),id);
        if(status.get("result")==null) throw new Problem(409,"result_not_published");return status.get("result");
    }
    @PostMapping("/api/v1/requests/{id}/cancel") Object cancel(Principal actor,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key) {return requests.action(actor.getName(),id,"cancel",key);}
    @PostMapping("/api/v1/requests/{id}/retry") Object retry(Principal actor,@PathVariable UUID id,@RequestHeader("Idempotency-Key") String key) {return requests.action(actor.getName(),id,"retry",key);}
    @GetMapping("/api/v1/requests/{id}/artifacts/{artifactId}") ResponseEntity<byte[]> download(Principal actor,@PathVariable UUID id,@PathVariable UUID artifactId) {
        return ResponseEntity.ok().contentType(MediaType.valueOf(requests.downloadType(actor.getName(),id)))
            .header("Content-Disposition","attachment; filename=result-artifact")
            .header("Cache-Control","no-store").body(requests.download(actor.getName(),id,artifactId));
    }
    @PostMapping("/internal/v1/requests/{id}/claim") Object claim(Principal worker,@PathVariable UUID id) {return requests.claim(id,worker.getName());}
    @PostMapping("/internal/v1/requests/next") Object next(Principal worker,@RequestBody Next body){if(body.worker_instance_id==null)throw new Problem(400,"invalid_input");return requests.next(worker.getName(),body.worker_instance_id);}
    // Streamed so a 400MiB part upload is not held in memory; single-file inputs stream the same way.
    @GetMapping("/internal/v1/attempts/{id}/input") ResponseEntity<org.springframework.core.io.InputStreamResource> workerInput(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch){
        var source=requests.input(id,lease_epoch,worker.getName());
        return ResponseEntity.ok().contentType(MediaType.valueOf("video/mp4")).contentLength(source.size()).header("Cache-Control","no-store").body(new org.springframework.core.io.InputStreamResource(source.stream()));
    }
    @PostMapping("/internal/v1/attempts/{id}/progress") Object progress(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch,@RequestBody Progress body){requests.progress(id,lease_epoch,worker.getName(),body.stage,body.completed_units,body.total_units,body.unit,body.process_wall_s);return Map.of("status","observed");}
    @PostMapping("/internal/v1/attempts/{id}/heartbeat") Object heartbeat(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch) {
        requests.heartbeat(id,lease_epoch,worker.getName());return Map.of("status","renewed");
    }
    @PostMapping(value="/internal/v1/attempts/{id}/artifacts",consumes=MediaType.APPLICATION_OCTET_STREAM_VALUE)
    Object stage(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch,@RequestHeader("X-Content-SHA256") String sha,HttpServletRequest request) throws IOException {
        byte[] bytes=request.getInputStream().readNBytes(maxBytes+1);
        if(bytes.length>maxBytes) throw new Problem(413,"artifact_too_large");
        return Map.of("artifact_id",requests.stage(id,lease_epoch,worker.getName(),bytes,sha));
    }
    @PostMapping("/internal/v1/attempts/{id}/complete") Object complete(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch,@RequestBody Finish body) {
        if(body.artifact_id==null) throw new Problem(400,"invalid_input");
        return requests.complete(id,lease_epoch,worker.getName(),body.artifact_id);
    }
    @PostMapping("/internal/v1/attempts/{id}/fail") Object fail(Principal worker,@PathVariable UUID id,@RequestParam long lease_epoch,@RequestParam(defaultValue="processing_failed") String code) {
        requests.fail(id,lease_epoch,worker.getName(),code);return Map.of("status","failed");
    }
    @GetMapping("/ops/v1/reconciliation") Object reconcile() {return requests.reconcile();}
    @SuppressWarnings("unchecked")
    @GetMapping("/ops/v1/runtime") Object runtime(@RequestParam(defaultValue="50") int limit){
        var result=requests.runtime(limit);
        for(var row:(List<Map<String,Object>>)result.get("requests"))row.put("contextual_publication",drafts.observe((UUID)row.get("request_id")));
        result.put("worker_orchestration",supervisor.status());return result;
    }
}
