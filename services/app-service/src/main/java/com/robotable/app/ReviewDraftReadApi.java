package com.robotable.app;

import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

/** A person may retrieve only their own registered reading draft. */
@RestController
@RequestMapping("/api/app/v1/reads")
class ReviewDraftReadApi {
    private final JdbcTemplate db; private final AppApi app; private final JsonMapper json=JsonMapper.builder().build();
    ReviewDraftReadApi(JdbcTemplate db,AppApi app) {this.db=db;this.app=app;}
    @GetMapping("/{readId}/draft")
    Map<String,Object> get(@Caller.Owner String owner,@PathVariable UUID readId) {
        UUID user=app.userId(owner);
        var rows=db.queryForList("""
            SELECT d.read_id,d.steps::text AS steps,d.steps_sha256,d.postprocess_version,d.record_client_id,d.shown_at,d.registered_at
              FROM app_service.step_read_draft d JOIN app_service.step_read r ON r.id=d.read_id WHERE d.read_id=? AND r.user_id=?
            """,readId,user);
        if(rows.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var result=new LinkedHashMap<String,Object>(rows.get(0));result.put("steps",json.readTree((String)result.get("steps")));return result;
    }
}
