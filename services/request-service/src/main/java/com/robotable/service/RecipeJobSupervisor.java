package com.robotable.service;

import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** One durable recipe job at a time. The DB attempt epoch fences late or duplicate completions. */
@Component @DependsOn("serviceMigrations")
final class RecipeJobSupervisor {
    private static final String WORKER="recipe-supervisor";
    private final Requests requests;
    private final RecipeProcessClient processor;
    private final boolean enabled;
    private final ExecutorService pool=Executors.newSingleThreadExecutor(r -> {Thread t=new Thread(r,"recipe-process");t.setDaemon(true);return t;});
    private Future<byte[]> active;
    private UUID requestId,attemptId;
    private long epoch;
    private Instant started,lastHeartbeat;
    private volatile String lastError;
    RecipeJobSupervisor(Requests requests,RecipeProcessClient processor,@Value("${service.recipe-auto-enabled:false}") boolean enabled) {
        this.requests=requests;this.processor=processor;this.enabled=enabled;
    }
    boolean available(){return enabled&&processor.configured()&&requests.recipeAvailable();}
    @Scheduled(fixedDelayString="${service.recipe-supervisor-poll-ms:1000}")
    synchronized void tick() {
        if(!enabled||!processor.configured())return;
        try {
            if(active==null) {
                Map<String,Object> claim=requests.nextRecipe(WORKER);
                if(claim==null)return;
                requestId=(UUID)claim.get("request_id");attemptId=(UUID)claim.get("attempt_id");epoch=((Number)claim.get("lease_epoch")).longValue();
                Map<String,Object> job=requests.recipeJobMetadata(requestId);
                started=Instant.now();lastHeartbeat=started;active=pool.submit(() -> processor.process(job));lastError=null;
                return;
            }
            if(!active.isDone() && Instant.now().isAfter(started.plus(Duration.ofHours(2).plusMinutes(1)))) {
                active.cancel(true);fail("recipe_process_timeout","recipe_process_uncertain");return;
            }
            if(!active.isDone()) {
                if(Instant.now().isAfter(lastHeartbeat.plusSeconds(10))) {
                    requests.heartbeat(attemptId,epoch,WORKER);lastHeartbeat=Instant.now();
                }
                return;
            }
            try {
                byte[] artifact=active.get();
                String sha=ArtifactStore.sha(artifact);
                UUID artifactId=requests.stage(attemptId,epoch,WORKER,artifact,sha);
                requests.complete(attemptId,epoch,WORKER,artifactId);
                clear();
            }catch(Exception e){
                // S15P31E109-880: the video was read and is not cooking; recorded as such so the app can say it
                if(e instanceof ExecutionException x && x.getCause() instanceof Problem p && "recipe_not_cooking".equals(p.code)){fail(p.code,"recipe_not_cooking");return;}
                fail(e instanceof ExecutionException && e.getCause()!=null?e.getCause().getClass().getSimpleName():e.getClass().getSimpleName(),"recipe_process_uncertain");}
        }catch(Problem p){
            lastError=p.code;
            if(active!=null){active.cancel(true);fail(p.code,"recipe_process_uncertain");}
            else if(attemptId!=null)fail(p.code,"recipe_preflight_failed");
        }catch(Exception e){
            lastError=e.getClass().getSimpleName();
            if(active!=null){active.cancel(true);fail(lastError,"recipe_process_uncertain");}
            else if(attemptId!=null)fail(lastError,"recipe_preflight_failed");
        }
    }
    private void fail(String detail,String code) {
        lastError=detail;
        try {requests.fail(attemptId,epoch,WORKER,code);}catch(Exception ignored){}
        clear();
    }
    private void clear() {active=null;requestId=null;attemptId=null;epoch=0;started=null;lastHeartbeat=null;}
    String lastError(){return lastError;}
    @jakarta.annotation.PreDestroy void stop(){pool.shutdownNow();}
}
