package com.robotable.service;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;

/**
 * Opt-in transfer of already accepted parts. The remote manifest is the durable acknowledgement:
 * after a crash or timeout the next pass reads remote status and resends only missing parts.
 * This class never asks the remote side to analyse an unfinished MP4.
 */
@Component @DependsOn("serviceMigrations")
final class RunpodUploadRelay {
    private final JdbcTemplate db;
    private final Path root;
    private final URI base;
    private final String key;
    private final HttpClient http;
    private volatile String lastError;
    private UUID cursor=new UUID(0,0);
    private final Set<UUID> purgedAck=new HashSet<>();

    @org.springframework.beans.factory.annotation.Autowired
    RunpodUploadRelay(JdbcTemplate db,@Value("${service.artifact-root}") String artifactRoot,
                      @Value("${service.runpod-upload-url:}") String url,
                      @Value("${service.runpod-upload-key:}") String key) {
        this(db,MediaInputs.uploadRoot(artifactRoot),url.isBlank()?null:URI.create(url.replaceAll("/+$", "")),key,
            HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build());
        if(base!=null && (!"https".equals(base.getScheme()) || key.isBlank()))
            throw new IllegalArgumentException("Runpod upload relay requires HTTPS and a server-only key");
    }

    // Package-private for a loopback-only HTTP boundary test; production constructor above requires HTTPS.
    RunpodUploadRelay(JdbcTemplate db,Path root,URI base,String key,HttpClient http) {
        this.db=db;this.root=root;this.base=base;this.key=key;this.http=http;
    }

    @Scheduled(fixedDelayString="${service.runpod-upload-poll-ms:2000}")
    void tick() {
        if(base==null)return;
        // One part per pass bounds memory, outbound bandwidth and DB work. A remote outage
        // never rolls back a customer's accepted upload; the next pass is a durable retry.
        try {
            var rows=db.queryForList("SELECT id,size_bytes,sha256,chunk_bytes,state,purged_at FROM robotable_service.upload_session WHERE (purged_at IS NOT NULL OR expires_at>clock_timestamp()) AND id>? ORDER BY id LIMIT 20",cursor);
            if(rows.isEmpty()) {cursor=new UUID(0,0);return;}
            for(var s:rows) {
                cursor=(UUID)s.get("id");
                if(transfer(s))break;
            }
            lastError=null;
        } catch(Exception e) {cursor=new UUID(0,0);lastError=e.getClass().getSimpleName();}
    }

    private boolean transfer(Map<String,Object> s) throws Exception {
        UUID id=(UUID)s.get("id");
        String prefix="/v1/uploads/"+id;
        if(s.get("purged_at")!=null) {
            if(purgedAck.add(id)) {
                try {request("DELETE",prefix,HttpRequest.BodyPublishers.noBody(),null,null);}
                catch(Exception e){purgedAck.remove(id);throw e;}
            }
            return false;
        }
        byte[] manifest=MediaInputs.JSON.writeValueAsBytes(Map.of("upload_id",id,"size_bytes",s.get("size_bytes"),"sha256",s.get("sha256"),"chunk_bytes",s.get("chunk_bytes")));
        request("POST","/v1/uploads",HttpRequest.BodyPublishers.ofByteArray(manifest),"application/json",null);
        JsonNode remote=MediaInputs.JSON.readTree(request("GET",prefix,HttpRequest.BodyPublishers.noBody(),null,null));
        Map<Integer,String> have=new HashMap<>();
        for(JsonNode p:remote.path("parts"))have.put(p.path("index").asInt(),p.path("sha256").asString());
        var local=db.queryForList("SELECT part_index,sha256 FROM robotable_service.upload_part WHERE upload_id=? ORDER BY part_index",id);
        for(var p:local) {
            int index=((Number)p.get("part_index")).intValue();String sha=p.get("sha256").toString().trim();
            if(sha.equals(have.get(index)))continue;
            if(have.containsKey(index))throw new IllegalStateException("remote_part_conflict");
            Path file=root.resolve(id.toString()).resolve(index+".part");
            request("PUT",prefix+"/parts/"+index,HttpRequest.BodyPublishers.ofFile(file),"application/octet-stream",sha);
            return true;
        }
        if("finalized".equals(s.get("state")) && "receiving".equals(remote.path("state").asString())) {
            request("POST",prefix+"/finalize",HttpRequest.BodyPublishers.noBody(),null,null);
            return true;
        }
        return false;
    }

    private byte[] request(String method,String path,HttpRequest.BodyPublisher body,String type,String sha) throws Exception {
        var b=HttpRequest.newBuilder(base.resolve(path)).timeout(Duration.ofSeconds(45)).header("Authorization","Bearer "+key)
            .method(method,body);
        if(type!=null)b.header("Content-Type",type);
        if(sha!=null)b.header("X-Part-Sha256",sha);
        var res=http.send(b.build(),HttpResponse.BodyHandlers.ofByteArray());
        if(res.statusCode()<200||res.statusCode()>299)throw new IllegalStateException("remote_http_"+res.statusCode());
        return res.body();
    }

    String lastError(){return lastError;}
    boolean configured(){return base!=null;}
}
