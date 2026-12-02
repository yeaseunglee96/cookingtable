package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.URI;
import java.net.http.*;
import java.sql.DriverManager;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/** Proves a narrow review runtime can operate without being a schema/table owner. */
class ReviewLeastPrivilegeIntegrationTest {
    @Test void nonOwnerCanReviewButCannotCreateOrMutateHistory() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE review_roles");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/review_roles"; UUID user=UUID.randomUUID(), read=UUID.randomUUID();
            try(var migrate=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url="+url,"--spring.datasource.username=postgres","--spring.datasource.password=","--spring.main.banner-mode=off")) {
                var db=migrate.getBean(JdbcTemplate.class);
                db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,?,?)",user,"owner","권한시험");
                db.update("INSERT INTO app_service.step_read(id,user_id,requested_model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at) VALUES (?,?,?,?,?,?,10,1,3,'ok',now())",read,user,"fixture","medium","v1","a".repeat(64));
                db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version) VALUES (?,?::jsonb,?,?)",read,"[{\"label\":\"x\",\"start_s\":0,\"end_s\":10}]","b".repeat(64),"v1");
                db.execute("CREATE ROLE review_runtime LOGIN PASSWORD 'fixture-only-password'");
                db.execute("GRANT USAGE ON SCHEMA app_service TO review_runtime");
                db.execute("GRANT SELECT ON app_service.app_user,app_service.owner_tombstone,app_service.step_read_draft TO review_runtime");
                db.execute("GRANT SELECT,UPDATE ON app_service.step_read TO review_runtime");
                db.execute("GRANT SELECT,INSERT,UPDATE ON app_service.review_session TO review_runtime");
                db.execute("GRANT SELECT,INSERT ON app_service.review_event TO review_runtime");
            }
            try(var runtime=new SpringApplicationBuilder(Application.class).run("--server.port=0","--spring.datasource.url="+url,"--spring.datasource.username=review_runtime","--spring.datasource.password=fixture-only-password","--spring.flyway.enabled=false","--spring.main.banner-mode=off","--app.auth.mode=dev-header")) {
                var h=HttpClient.newHttpClient();var j=JsonMapper.builder().build();String base="http://127.0.0.1:"+runtime.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var body=Map.of("client_review_id","leastpriv-0001","read_id",read.toString(),"video_duration_s",10);
                var request=HttpRequest.newBuilder(URI.create(base+"/reads/"+read+"/reviews")).header("X-Owner-Id","owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(body))).build();
                var result=h.send(request,HttpResponse.BodyHandlers.ofString());assertEquals(201,result.statusCode(),result.body());
                String id=j.readTree(result.body()).path("review_id").asString();
                var event=Map.of("client_event_id","least-event-1","kind","accepted_unchanged","accepted_steps",List.of(Map.of("label","x","start_s",0,"end_s",10)));
                var send=HttpRequest.newBuilder(URI.create(base+"/reviews/"+id+"/events")).header("X-Owner-Id","owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(j.writeValueAsString(event))).build();
                assertEquals(201,h.send(send,HttpResponse.BodyHandlers.ofString()).statusCode());
                try(var conn=DriverManager.getConnection(url,"review_runtime","fixture-only-password"); var st=conn.createStatement()) {
                    try(var privileges=st.executeQuery("SELECT has_function_privilege('review_runtime','app_service.participation_capture()','EXECUTE')")) {
                        assertTrue(privileges.next());assertFalse(privileges.getBoolean(1));
                    }
                    st.execute("CREATE TEMP TABLE review_event(id uuid)");
                    assertThrows(java.sql.SQLException.class,()->st.execute("CREATE TRIGGER forged_capture AFTER INSERT ON review_event FOR EACH ROW EXECUTE FUNCTION app_service.participation_capture()"));
                    assertThrows(java.sql.SQLException.class,()->st.execute("CREATE TABLE app_service.forbidden_test(id int)"));
                    assertThrows(java.sql.SQLException.class,()->st.execute("UPDATE app_service.review_session SET video_duration_s=99"));
                }
            }
        }
    }
}
