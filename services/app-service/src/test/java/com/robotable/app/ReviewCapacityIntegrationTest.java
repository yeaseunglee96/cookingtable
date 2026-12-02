package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfSystemProperty;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Explicitly invoked local capacity experiment, never a production or model test. */
class ReviewCapacityIntegrationTest {
    @Test @EnabledIfSystemProperty(named="review.load",matches="true")
    void oneHundredSyntheticOwnersCanStartAndAccept() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start();
            var app=new SpringApplicationBuilder(Application.class).run("--server.address=127.0.0.1","--server.port=0",
                "--spring.datasource.url=jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/postgres","--spring.datasource.username=postgres",
                "--spring.datasource.password=","--spring.main.banner-mode=off","--app.auth.mode=dev-header")) {
            var db=app.getBean(JdbcTemplate.class);var json=JsonMapper.builder().build();var http=HttpClient.newHttpClient();
            String base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
            var steps=List.of(Map.<String,Object>of("label","fixture","start_s",0,"end_s",10));
            var reads=new ArrayList<UUID>();
            for(int i=0;i<100;i++) {
                UUID user=UUID.randomUUID(), read=UUID.randomUUID(); reads.add(read);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"load-owner-"+i,"load-nick-"+i);
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,json.writeValueAsString(steps),ReadTrailApi.stepsSha(steps),"v1");
            }
            var starts=new AtomicInteger(); var retries=new AtomicInteger(); var accepts=new AtomicInteger(); var errors=new ConcurrentLinkedQueue<String>();
            long started=System.nanoTime(); var pool=Executors.newFixedThreadPool(5); var futures=new ArrayList<Future<?>>();
            try {
                for(int i=0;i<100;i++) {final int n=i;futures.add(pool.submit(()->{
                    try {
                        String owner="load-owner-"+n, path="/reads/"+reads.get(n)+"/reviews";
                        var start=Map.of("client_review_id","load-review-"+n,"read_id",reads.get(n).toString(),"video_duration_s",10);
                        var a=post(http,json,base+path,owner,start); if(a.statusCode()!=201){errors.add("start "+a.statusCode());return;} starts.incrementAndGet();
                        String review=json.readTree(a.body()).path("review_id").asString();
                        var retry=post(http,json,base+path,owner,start); if(retry.statusCode()!=200){errors.add("retry "+retry.statusCode());return;} retries.incrementAndGet();
                        var done=post(http,json,base+"/reviews/"+review+"/events",owner,Map.of("client_event_id","load-accept-"+n,"kind","accepted_unchanged","accepted_steps",steps));
                        if(done.statusCode()!=201){errors.add("accept "+done.statusCode());return;} accepts.incrementAndGet();
                    } catch(Exception ex) {errors.add(ex.getClass().getSimpleName());}
                }));}
                for(var f:futures) f.get(2,TimeUnit.MINUTES);
            } finally {pool.shutdownNow();}
            long elapsedMs=TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-started);
            System.out.println("REVIEW_CAPACITY synthetic_owners=100 concurrency=5 starts="+starts+" retries="+retries+" accepts="+accepts+" errors="+errors.size()+" elapsed_ms="+elapsedMs+" error_kinds="+new TreeSet<>(errors));
            assertTrue(errors.isEmpty(),errors.toString()); assertEquals(100,starts.get()); assertEquals(100,retries.get());assertEquals(100,accepts.get());
            assertEquals(100,db.queryForObject("SELECT count(*) FROM app_service.review_session",Integer.class));
            assertEquals(100,db.queryForObject("SELECT count(*) FROM app_service.review_event",Integer.class));
        }
    }
    static HttpResponse<String> post(HttpClient http,JsonMapper json,String url,String owner,Object body) throws Exception {
        return http.send(HttpRequest.newBuilder(URI.create(url)).header("X-Owner-Id",owner).header("Content-Type","application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
}
