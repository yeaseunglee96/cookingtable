package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigDecimal;
import java.net.URI;
import java.net.http.*;
import java.util.*;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

/**
 * QA 1-6 (S15P31E109-841): 120.0초 영상인데 1초 1장 판독의 마지막 단계가 121초에서 끝나는 초안.
 * 기록장 저장(+1초 허용)은 되는데 별점·확인 완료(+0.5초 허용)만 422로 거절되던 결함을 실제 PostgreSQL·HTTP로 재현한다.
 */
class DraftEndToleranceIntegrationTest {
    final JsonMapper json=JsonMapper.builder().build();
    final HttpClient http=HttpClient.newHttpClient();
    static final List<Map<String,Object>> STEPS=List.of(
        Map.of("label","재료 손질","start_s",0,"end_s",40),
        Map.of("label","떡 넣기","start_s",40,"end_s",80),
        Map.of("label","끓이기","start_s",80,"end_s",110),
        Map.of("label","그릇에 담기","start_s",110,"end_s",121));
    String base;
    HttpResponse<String> call(String owner,String method,String path,Object body) throws Exception {
        return http.send(HttpRequest.newBuilder(URI.create(base+path)).header("X-Owner-Id",owner).header("Content-Type","application/json")
            .method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
    }
    UUID reading(JdbcTemplate db,UUID user,String clientId,List<Map<String,Object>> steps) throws Exception {
        UUID read=UUID.randomUUID();
        db.update("INSERT INTO app_service.step_read(id,user_id,record_client_id,requested_model,model,effort,prompt_version,prompt_sha256,seconds,frames,every_s,state,finished_at,build_id) VALUES (?,?,?,?,?,'medium','fixture-v1',?,120,120,1,'ok',now(),?)",
            read,user,clientId,"requested-fixture","actual-fixture","a".repeat(64),"b".repeat(16));
        db.update("INSERT INTO app_service.step_read_draft(read_id,steps,steps_sha256,postprocess_version,record_client_id) VALUES (?,?::jsonb,?,'fixture-post-v1',?)",
            read,json.writeValueAsString(steps),ReadTrailApi.stepsSha(steps),clientId);
        return read;
    }

    HttpResponse<String> accept(UUID read,String clientReviewId,List<Map<String,Object>> steps) throws Exception {
        var start=call("owner","POST","/reads/"+read+"/reviews",Map.of("client_review_id",clientReviewId,"read_id",read.toString(),
            "video_duration_s",120.0,"client_observed_at","2026-11-16T10:19:00+09:00"));
        assertEquals(201,start.statusCode(),start.body());
        String review=json.readTree(start.body()).path("review_id").asString();
        return call("owner","POST","/reviews/"+review+"/events",Map.of("client_event_id",clientReviewId+"-accept","kind","accepted_unchanged","accepted_steps",steps));
    }

    @Test void draftEndingOneSecondPastTheVideoCanBeRatedAndReviewed() throws Exception {
        try(var pg=EmbeddedPostgres.builder().setPort(0).setServerConfig("listen_addresses","127.0.0.1").start()) {
            new JdbcTemplate(pg.getPostgresDatabase()).execute("CREATE DATABASE draft_end_test");
            try(var app=ReviewRecoveryIntegrationTest.start("jdbc:postgresql://127.0.0.1:"+pg.getPort()+"/draft_end_test")) {
                var db=app.getBean(JdbcTemplate.class);base="http://127.0.0.1:"+app.getEnvironment().getProperty("local.server.port")+"/api/app/v1";
                assertEquals(201,call("owner","POST","/users",Map.of("nickname","떡국시험")).statusCode());
                assertEquals(200,call("owner","PUT","/records/rmwik",Map.of("dish","떡국","recorded_on","2026-11-16","duration_s",120.0)).statusCode());
                UUID user=db.queryForObject("SELECT id FROM app_service.app_user WHERE owner_id='owner'",UUID.class);
                UUID read=reading(db,user,"rmwik",STEPS);
                // 기록장 저장은 원래도 +1초까지 허용했다.
                var saved=call("owner","POST","/records/rmwik/steps",Map.of("base_revision",0,"analyzer","ignored","steps",STEPS,"read_id",read.toString(),"confirm_mode","all"));
                assertEquals(201,saved.statusCode(),saved.body());

                // 별점: 서버가 read_id로 가져온 초안(end 121)을 검사한다.
                var rating=call("owner","POST","/records/rmwik/ratings",new HashMap<>(Map.of("client_rating_id","qa16-rating-001","rating_schema","segment_label_v1",
                    "segment_score",4,"label_score",5,"scale",5,"rated_at","2026-11-16T10:20:00+09:00","read_id",read.toString(),"rated_revision",1,
                    "problem_steps",List.of(Map.of("index",3,"start_s",110,"end_s",121)))));
                assertEquals(201,rating.statusCode(),rating.body());

                // 확인 완료: 앱은 기록 없이 판독에 묶인 확인(/reads/{read}/reviews)을 열고 그대로 맞다고 보낸다.
                // 새 판독은 등록 때 영상 길이(120.0)로 잘려 저장되므로 확인 완료가 통과한다.
                var clipped=new ArrayList<>(STEPS);clipped.set(3,Map.of("label","그릇에 담기","start_s",110,"end_s",120.0));
                UUID clippedRead=reading(db,user,"rmwik",clipped);
                assertEquals(201,accept(clippedRead,"qa16-review-0002",clipped).statusCode());
                // 이미 저장된 121초 초안의 확인 완료: DB 함수 review_completion_matches도 V51부터 1초 여유를 둔다(S15P31E109-842).
                // V50까지는 기록 없는 확인에 0.5초만 두어 이 요청이 거절됐다(DB 함수 시험은 DraftEndDbToleranceTest).
                var storedAccepted=accept(read,"qa16-review-0001",STEPS);
                assertEquals(201,storedAccepted.statusCode(),storedAccepted.body());

                // 여유는 1초까지만: 영상 끝을 1초 넘게 지나는 초안은 여전히 거절한다.
                var tooLong=new ArrayList<>(STEPS);tooLong.set(3,Map.of("label","그릇에 담기","start_s",110,"end_s",121.5));
                UUID longRead=reading(db,user,"rmwik",tooLong);
                var longRating=call("owner","POST","/records/rmwik/ratings",new HashMap<>(Map.of("client_rating_id","qa16-rating-002","rating_schema","segment_label_v1",
                    "segment_score",4,"label_score",5,"scale",5,"rated_at","2026-11-16T10:21:00+09:00","read_id",longRead.toString())));
                assertEquals(422,longRating.statusCode(),longRating.body());
                // 확인 완료도 1초를 넘는 초안은 거절한다(Java 검사).
                assertEquals(422,accept(longRead,"qa16-review-0003",tooLong).statusCode());
            }
        }
    }

    @Test void newReadingsAreClippedToTheRecordedVideoLength() {
        // 1초 1장 판독: 120.0초 영상의 사진은 0..119초, 마지막 사진을 덮는 단계는 121초에서 끝난다.
        var reading=Map.<String,Object>of("recipe",List.of(
            Map.of("start",0,"end",110,"step","끓이기"),Map.of("start",110,"end",121,"step","담기")),"ko",List.of("끓이기","담기"));
        var steps=AnalysisOriginalProcessor.steps(reading,120,new BigDecimal("120.0"));
        assertEquals(2,steps.size());
        assertEquals(0,new BigDecimal("120.0").compareTo((BigDecimal)steps.get(1).get("end_s")));
        assertEquals(0,BigDecimal.valueOf(110).compareTo((BigDecimal)steps.get(1).get("start_s")));
        // 기록 길이가 영상보다 짧아 마지막 단계가 통째로 영상 밖이면 그 단계만 뺀다.
        var outside=Map.<String,Object>of("recipe",List.of(
            Map.of("start",0,"end",119,"step","끓이기"),Map.of("start",119,"end",120,"step","담기")),"ko",List.of("끓이기","담기"));
        var kept=AnalysisOriginalProcessor.steps(outside,120,new BigDecimal("118.8"));
        assertEquals(1,kept.size());
        assertEquals(0,new BigDecimal("118.8").compareTo((BigDecimal)kept.get(0).get("end_s")));
    }
}
