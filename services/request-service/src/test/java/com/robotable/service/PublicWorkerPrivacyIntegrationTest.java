package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;
import java.util.*;

/** Actual isolated role HTTP, seeded supervisor diagnostic state only; no worker/job/media/model launch. */
class PublicWorkerPrivacyIntegrationTest {
    @Test void publicDiagnosticProjectionCannotRevealAnotherRequestIdentityWhileOpsRetainsTrace() throws Exception {
        var h=new ServiceIntegrationTest();h.start();
        try {
            var supervisor=h.app.getBean(LocalMediaSupervisor.class);UUID marker=UUID.randomUUID();
            // Adversarial fixture setup models a populated diagnostic without executing any worker.
            ReflectionTestUtils.setField(supervisor,"currentRequest",marker);
            var ops=h.http("ops","GET","/ops/v1/runtime",null);assertEquals(200,ops.code());var internal=ops.body().get("worker_orchestration");assertEquals(marker.toString(),internal.get("last_request_id").asText());
            var health=h.http(null,"GET","/api/healthz",null);assertEquals(200,health.code());
            var views=new ArrayList<tools.jackson.databind.JsonNode>();views.add(health.body());
            for(String who:List.of("alice","bob")){var caps=h.http(who,"GET","/api/v1/capabilities",null);assertEquals(200,caps.code());views.add(caps.body());}
            for(var view:views){
                assertFalse(view.toString().contains(marker.toString()),"public HTTP must not include worker request identity");var publicStatus=view.get("worker_orchestration");assertNotNull(publicStatus.get("last_request_id"),"Preserve the existing nullable key for compatibility");assertTrue(publicStatus.get("last_request_id").isNull());
                for(String key:List.of("configured","active","health","circuit_open","next_start_at","worker_code_sha256","worker_dependency_sha256","max_jobs_per_process","max_concurrent_processes"))assertEquals(internal.get(key),publicStatus.get(key),key);
            }
            assertEquals(marker.toString(),supervisor.status().get("last_request_id").toString(),"Public projection must not mutate internal diagnostics");
            for(String who:List.of("alice","bob","worker","researcher"))assertEquals(403,h.http(who,"GET","/ops/v1/runtime",null).code());assertEquals(401,h.http(null,"GET","/ops/v1/runtime",null).code());
            ReflectionTestUtils.setField(supervisor,"currentRequest",null);
        }finally{h.stop();}
    }
}
