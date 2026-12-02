package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.TimeUnit;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import tools.jackson.databind.json.JsonMapper;

/** 운영 JAR 사본을 합성 PostgreSQL에서만 실행한다. 운영 연결·쓰기·환경 파일을 받지 않는다. */
class ReleaseUpgradeCompatibilityTest {
    final JsonMapper json=JsonMapper.builder().build();
    record Snapshot(List<String> columns,List<String> rows) {}
    Map<String,Snapshot> snapshots(JdbcTemplate db) {
        var out=new LinkedHashMap<String,Snapshot>();
        for(var table:db.queryForList("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema IN ('app_service','reward') AND table_type='BASE TABLE' AND table_name<>'flyway_schema_history' ORDER BY 1,2")) {
            String schema=table.get("table_schema").toString(),name=table.get("table_name").toString();
            var cols=db.queryForList("SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=? ORDER BY ordinal_position",String.class,schema,name);
            out.put(schema+"."+name,new Snapshot(cols,rows(db,schema+"."+name,cols)));
        }
        return out;
    }
    List<String> rows(JdbcTemplate db,String table,List<String> cols) {
        String columns=String.join(",",cols.stream().map(c->"\""+c+"\"").toList());
        return db.queryForList("SELECT to_jsonb(x)::text FROM (SELECT "+columns+" FROM "+table+") x ORDER BY to_jsonb(x)::text",String.class);
    }
    @Test void v34RowsAndOldBinaryAreCheckedAgainstV42() throws Exception {
        String baseline=System.getenv("REVIEW_BASELINE_JAR"),evidenceDir=System.getenv("REVIEW_RELEASE_EVIDENCE");
        Assumptions.assumeTrue(baseline!=null && evidenceDir!=null && Files.isRegularFile(Path.of(baseline)),"운영 JAR 읽기 사본과 근거 폴더가 필요하다");
        Path evidence=Path.of(evidenceDir);Files.createDirectories(evidence);
        assertEquals("f2780bc8222e7ed914b1af1ba90d5592a6e7810153136518bcd4d8ff0dc9c12f",HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(Path.of(baseline)))));
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE release_upgrade");
            String url="jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/release_upgrade";
            Flyway.configure().dataSource(url,"postgres","").schemas("app_service").defaultSchema("app_service").target("34").load().migrate();
            var db=new JdbcTemplate(new DriverManagerDataSource(url,"postgres",""));
            UUID user=UUID.randomUUID(),record=UUID.randomUUID(),read=UUID.randomUUID(),session=UUID.randomUUID();
            db.update("INSERT INTO app_service.app_user(id,owner_id,nickname) VALUES (?,'release-owner','복귀시험')",user);
            db.update("INSERT INTO app_service.record(id,user_id,client_id,dish,recorded_on,duration_s) VALUES (?,?,'release-record','요리',current_date,10)",record,user);
            ReviewEventIntegrityIntegrationTest.seedRead(db,read,user,"release-record");
            String steps=db.queryForObject("SELECT steps::text FROM app_service.step_read_draft WHERE read_id=?",String.class,read);
            db.update("INSERT INTO app_service.step_revision(record_id,revision,analyzer,steps,fixed_count,read_id,confirm_mode) VALUES (?,1,'fixture',?::jsonb,0,?,'all')",record,steps,read);
            db.update("INSERT INTO app_service.consent_event(record_id,seq,train) VALUES (?,1,true)",record);
            db.update("INSERT INTO app_service.result_rating(id,user_id,record_id,client_rating_id,score,scale,rated_at,draft_steps,train_consent_at_rating,read_id) VALUES (?,?,?,'old-release-rating',2,2,now(),?::jsonb,true,?)",UUID.randomUUID(),user,record,steps,read);
            db.update("INSERT INTO app_service.usage_consent_event(id,user_id,purpose,seq,decision,client_event_id,policy_version,policy_text) VALUES (?,?,'testimonial_use',1,'withdrawn','old-release-consent','old-policy','합성 이전 문구')",UUID.randomUUID(),user);
            db.update("INSERT INTO app_service.record_cover(user_id,client_id,jpeg) VALUES (?,'release-record',decode('ffd8ff00','hex'))",user);
            db.update("INSERT INTO app_service.review_session(id,user_id,record_id,client_review_id,read_id,video_identity_source,video_duration_s) VALUES (?,?,?,'release-review',?,'unknown',10)",session,user,record,read);
            db.update("INSERT INTO app_service.review_revision(id,session_id,client_revision_id,steps) VALUES (?,?,'release-revision',?::jsonb)",UUID.randomUUID(),session,steps);
            var before=snapshots(db);var report=new LinkedHashMap<String,Object>();
            try(var current=ReviewRecoveryIntegrationTest.start(url)) {
                var preservation=new ArrayList<Map<String,Object>>();
                for(var item:before.entrySet()) {
                    var after=rows(db,item.getKey(),item.getValue().columns());
                    assertTrue(after.containsAll(item.getValue().rows()),item.getKey()+"의 기존 값 보존");
                    preservation.add(Map.of("table",item.getKey(),"before_rows",item.getValue().rows().size(),"after_rows",after.size(),"all_existing_values_preserved",true));
                }
                report.put("preservation",preservation);
                String base="http://127.0.0.1:"+current.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                var body=Map.of("client_rating_id","new-release-rating","rating_schema","segment_label_v1","segment_score",2,"label_score",4,"scale",5,"read_id",read.toString(),"rated_revision",1,"rated_at","2026-11-13T09:00:00+09:00");
                var saved=HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(base+"/records/release-record/ratings")).header("X-Owner-Id","release-owner").header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
                assertEquals(201,saved.statusCode(),saved.body());
                report.put("candidate_dual_rating_http",saved.statusCode());
                report.put("migrations",db.queryForList("SELECT version,script,checksum,success FROM app_service.flyway_schema_history ORDER BY installed_rank"));
            }
            int port;try(var socket=new java.net.ServerSocket(0,1,InetAddress.getLoopbackAddress())) {port=socket.getLocalPort();}
            Path oldLog=evidence.resolve("baseline_on_v42.log");
            Process old=baseline(baseline,url,port,oldLog,null);boolean started=false;
            try {
                var client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(1)).build();long until=System.nanoTime()+Duration.ofSeconds(45).toNanos();
                while(old.isAlive() && System.nanoTime()<until) {
                    try {var result=client.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:"+port+"/api/app/v1/records/release-record/ratings")).timeout(Duration.ofSeconds(1)).header("X-Owner-Id","release-owner").GET().build(),HttpResponse.BodyHandlers.ofString());
                        if(result.statusCode()==200) {started=true;report.put("baseline_ratings",json.readTree(result.body()));break;}
                    } catch(Exception ignored) { }
                    Thread.sleep(200);
                }
            } finally {old.destroy();if(!old.waitFor(10,TimeUnit.SECONDS)) old.destroyForcibly();}
            report.put("baseline_started_on_v42",started);
            Path exportLog=evidence.resolve("baseline_feedback_on_v42.log");
            Process export=baseline(baseline,url,port,exportLog,evidence.resolve("baseline_feedback.json"));
            assertTrue(export.waitFor(45,TimeUnit.SECONDS),"이전 집계 실행 제한시간");
            report.put("baseline_feedback_exit",export.exitValue());
            String log=Files.readString(exportLog);report.put("baseline_feedback_null_score_failure",log.contains("NullPointerException") && log.contains("FeedbackExport"));
            report.put("binary_only_rollback_safe",false);
            report.put("limitation","구형 평가는 두 축을 반환하지 않으며 nullable score를 해석하지 못하는 이전 집계가 있으므로 신규 두축 쓰기 이후 단순 바이너리 복귀를 안전하다고 판정하지 않는다.");
            Files.writeString(evidence.resolve("upgrade_compatibility.json"),json.writerWithDefaultPrettyPrinter().writeValueAsString(report));
            assertTrue(started,"실제 운영 JAR의 기본 API 시작 여부는 로그와 함께 확인");
            assertNotEquals(0,export.exitValue(),"이전 집계의 신규 score=NULL 비호환을 실제 바이너리로 확인");
            assertTrue(log.contains("NullPointerException") && log.contains("FeedbackExport"),"알려진 비호환과 무관한 실패가 아니어야 함");
        }
    }
    Process baseline(String jar,String url,int port,Path log,Path feedback) throws Exception {
        var args=new ArrayList<>(List.of(Path.of(System.getProperty("java.home"),"bin","java.exe").toString(),"-jar",jar,
            "--server.address=127.0.0.1","--server.port="+port,"--spring.datasource.url="+url,"--spring.datasource.username=postgres","--spring.datasource.password=",
            "--app.auth.mode=dev-header","--READ_ENABLED=false","--app.request-service-url=","--app.request-service-key=","--spring.main.banner-mode=off"));
        if(feedback!=null) args.add("--app.feedback-to="+feedback);
        return new ProcessBuilder(args).redirectErrorStream(true).redirectOutput(log.toFile()).start();
    }
}
