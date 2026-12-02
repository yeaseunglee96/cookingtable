package com.robotable.service;

import java.nio.file.*;
import java.time.*;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.context.event.EventListener;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** Explicit local-only orchestration: one pinned reviewed CPU worker, one claim per child, no paid calls. */
@Component @DependsOn("serviceMigrations")
public class LocalMediaSupervisor {
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private Clock clock=Clock.systemUTC();
    private final Path root;
    private final String script,expectedSha,dependencySha,python,password;
    private final boolean local;
    private volatile boolean ready;
    private Process child;
    private Instant began;
    private Integer exitCode;
    private String error;
    private long launched;
    private UUID currentRequest;
    private int startupFailures;
    private Instant nextStart;
    private boolean circuitOpen;
    LocalMediaSupervisor(DataSource ds,PlatformTransactionManager manager,Environment env,@Value("${service.artifact-root}") String artifactRoot,
        @Value("${service.worker-script:}") String script,@Value("${service.worker-script-sha256:}") String expectedSha,
        @Value("${service.worker-dependency-sha256:}") String dependencySha,
        @Value("${service.worker-python:python}") String python,@Value("${service.worker-password:}") String password) {
        db=new JdbcTemplate(ds);tx=new TransactionTemplate(manager);root=Path.of(artifactRoot).toAbsolutePath().normalize().resolve("worker-private");
        this.script=script;this.expectedSha=expectedSha;this.dependencySha=dependencySha;this.python=python;this.password=password;
        local=Arrays.asList(env.getActiveProfiles()).contains("local-fixture")&&"127.0.0.1".equals(env.getProperty("server.address"))&&"8000".equals(env.getProperty("server.port"));
    }
    void useClock(Clock clock){this.clock=clock;} // Package-private deterministic backoff verification; not an HTTP control.
    @EventListener(ApplicationReadyEvent.class) void ready(){ready=true;}
    private boolean configured(){return local&&!script.isBlank()&&expectedSha.matches("[a-f0-9]{64}")&&dependencySha.matches("[a-f0-9]{64}")&&!password.isBlank();}
    @Scheduled(fixedDelay=1000)
    public synchronized void tick() {
        if(!ready||!configured())return;
        try {
        if(child!=null) {
            if(child.isAlive()) {
                if(clock.instant().isAfter(began.plusSeconds(45))){child.descendants().forEach(p->p.destroyForcibly());child.destroyForcibly();error="worker_process_timeout";}
                return;
            }
            exitCode=child.exitValue();child=null;
            String state=db.queryForObject("SELECT state FROM robotable_service.request WHERE id=?",String.class,currentRequest);
            if(List.of("succeeded","failed","cancelled").contains(state)){startupFailures=0;nextStart=null;}
            else {
                startupFailures++;error="worker_did_not_finish_request";
                nextStart=clock.instant().plusSeconds(1L<<startupFailures);
                if(startupFailures>=3){circuitOpen=true;error="worker_startup_circuit_open";}
            }
        }
            // DB-clock expiry is a domain failure, not a Python/configuration failure. Preserve evidence and rows.
            tx.executeWithoutResult(t -> {
                var expired=db.queryForList("SELECT r.id,r.current_attempt FROM robotable_service.request r JOIN robotable_service.media_input i ON i.id=r.input_id WHERE r.result_kind='media-analysis-only' AND i.expires_at<=clock_timestamp() AND (r.state='queued' OR (r.state IN ('running','publishing') AND EXISTS(SELECT 1 FROM robotable_service.attempt a WHERE a.id=r.current_attempt AND a.lease_until<=clock_timestamp()))) FOR UPDATE OF r SKIP LOCKED");
                for(var row:expired){
                    if(row.get("current_attempt")!=null)db.update("UPDATE robotable_service.attempt SET state='expired',ended_at=clock_timestamp() WHERE id=? AND state='running'",row.get("current_attempt"));
                    db.update("UPDATE robotable_service.request SET state='failed',error_code='input_expired',retryable=false,revision=revision+1,updated_at=clock_timestamp() WHERE id=?",row.get("id"));
                }
            });
            if(circuitOpen||(nextStart!=null&&clock.instant().isBefore(nextStart)))return;
            var pending=db.queryForList("SELECT r.id FROM robotable_service.request r WHERE input_id IS NOT NULL AND result_kind='media-analysis-only' AND (state='queued' OR (state IN ('running','publishing') AND EXISTS(SELECT 1 FROM robotable_service.attempt a WHERE a.id=r.current_attempt AND a.lease_until<=clock_timestamp()))) ORDER BY r.accepted_at,r.id LIMIT 1",UUID.class);
            if(pending.isEmpty())return; // A failed request is never automatically retried.
            Path source=Path.of(script).toAbsolutePath().normalize();
            Path dependency=source.getParent().resolve("media_worker.py");
            if(!Files.isRegularFile(source,LinkOption.NOFOLLOW_LINKS)||!Files.isRegularFile(dependency,LinkOption.NOFOLLOW_LINKS)){error="worker_code_pin_mismatch";circuitOpen=true;return;}
            byte[] sourceBytes=Files.readAllBytes(source),dependencyBytes=Files.readAllBytes(dependency);
            if(!ArtifactStore.sha(sourceBytes).equals(expectedSha)||!ArtifactStore.sha(dependencyBytes).equals(dependencySha)){error="worker_code_pin_mismatch";circuitOpen=true;return;}
            Files.createDirectories(root);long retained=0;
            try(var paths=Files.walk(root)){for(Path p:paths.filter(x->Files.isRegularFile(x,LinkOption.NOFOLLOW_LINKS)).toList())retained+=Files.size(p);}
            if(retained>134217728){error="worker_private_capacity";circuitOpen=true;return;}
            Path run=root.resolve(UUID.randomUUID().toString());Files.createDirectory(run);
            Path code=run.resolve("code");Files.createDirectory(code);
            Files.write(code.resolve("service_worker.py"),sourceBytes,StandardOpenOption.CREATE_NEW);Files.write(code.resolve("media_worker.py"),dependencyBytes,StandardOpenOption.CREATE_NEW);
            var builder=new ProcessBuilder(python,code.resolve("service_worker.py").toString(),"--origin","http://127.0.0.1:8000","--out",run.resolve("work").toString(),"--request-id",pending.get(0).toString(),"--max-jobs","1");
            builder.environment().put("ROBOTABLE_WORKER_USER","worker");builder.environment().put("ROBOTABLE_WORKER_PASSWORD",password);
            builder.redirectOutput(run.resolve("stdout.log").toFile());builder.redirectError(run.resolve("stderr.log").toFile());
            child=builder.start();currentRequest=pending.get(0);began=clock.instant();launched++;error=null;
        }catch(Exception e){error="local_worker_configuration_error";circuitOpen=true;}
    }
    /** Public/global health keeps the existing nullable key without exposing a customer request identity. */
    public synchronized Map<String,Object> publicStatus() {
        var result=status();result.put("last_request_id",null);return result;
    }
    public synchronized Map<String,Object> status() {
        var m=new LinkedHashMap<String,Object>();m.put("mode","on-demand-bounded-local-process");m.put("configured",configured());m.put("active",child!=null&&child.isAlive());
        m.put("last_started_at",began);m.put("last_exit_code",exitCode);m.put("last_error",error);m.put("launch_count",launched);
        m.put("circuit_open",circuitOpen);m.put("startup_failure_count",startupFailures);m.put("max_consecutive_unfinished_starts",3);m.put("next_start_at",nextStart);m.put("last_request_id",currentRequest);
        m.put("health",!configured()?"disabled":circuitOpen?"blocked":child!=null&&child.isAlive()?"active":nextStart!=null&&clock.instant().isBefore(nextStart)?"backoff":"ready");
        m.put("worker_code_sha256",expectedSha.isBlank()?null:expectedSha);m.put("worker_dependency_sha256",dependencySha.isBlank()?null:dependencySha);m.put("max_process_wall_s",45);m.put("max_jobs_per_process",1);m.put("max_concurrent_processes",1);m.put("private_retained_start_threshold_bytes",134217728);
        return m; // No absolute path, command, credentials or private worker receipt.
    }
    @jakarta.annotation.PreDestroy public synchronized void stop(){if(child!=null&&child.isAlive()){child.descendants().forEach(p->p.destroyForcibly());child.destroyForcibly();}}
}
