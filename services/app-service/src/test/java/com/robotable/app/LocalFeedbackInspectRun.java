package com.robotable.app;

import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import tools.jackson.databind.json.JsonMapper;

/** LocalReviewRun의 합성 DB만 읽으며 운영 연결·토큰·실사용자 정보를 받지 않는다. */
public class LocalFeedbackInspectRun {
    public static void main(String[] args) {
        int port=Integer.parseInt(args[0]);if(port<1024 || port>65535) throw new IllegalArgumentException("local fixture port required");
        var db=new JdbcTemplate(new DriverManagerDataSource("jdbc:postgresql://127.0.0.1:"+port+"/review_ui_fixture","postgres",""));
        var out=new LinkedHashMap<String,Object>();
        for(var item:Map.of(
            "ratings","SELECT client_rating_id,score,scale,segment_score,label_score,rating_schema,read_id,rated_revision,model,prompt_version,pipeline_version,received_at FROM app_service.result_rating",
            "usage_consents","SELECT user_id,purpose,seq,decision,policy_version,presented_policy_version,received_at FROM app_service.usage_consent_event",
            "pledges","SELECT registration_id,document_version,document_sha256,items,checked,received_at FROM app_service.participation_pledge",
            "revisions","SELECT session_id,client_revision_id,parent_revision_id,changes,created_at FROM app_service.review_revision"
        ).entrySet()) out.put(item.getKey(),db.queryForObject("SELECT coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb)::text FROM ("+item.getValue()+") x",String.class));
        System.out.println(JsonMapper.builder().build().writeValueAsString(out));
    }
}
