package com.robotable.service;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class RunpodUploadRelayTest {
    @TempDir Path root;

    @Test void acceptedPartRetriesAfterHttpFailureAndFinalizesOnlyAfterLocalApproval() throws Exception {
        UUID id=UUID.randomUUID();byte[] bytes="synthetic-part".getBytes();
        String sha=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        Files.createDirectories(root.resolve(id.toString()));Files.write(root.resolve(id.toString()).resolve("0.part"),bytes);
        JdbcTemplate db=mock(JdbcTemplate.class);
        var row=new HashMap<String,Object>();row.put("id",id);row.put("size_bytes",(long)bytes.length);row.put("sha256",sha);row.put("chunk_bytes",bytes.length);row.put("state","receiving");
        when(db.queryForList(contains("upload_session"),any(Object[].class))).thenAnswer(x -> List.of(row));
        when(db.queryForList(contains("upload_part"),any(Object[].class))).thenReturn(List.of(Map.of("part_index",0,"sha256",sha)));
        AtomicInteger put=new AtomicInteger(),finalize=new AtomicInteger(),deletes=new AtomicInteger(),auth=new AtomicInteger(),process=new AtomicInteger();
        boolean[] stored={false};
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/",exchange -> {
            String path=exchange.getRequestURI().getPath();String method=exchange.getRequestMethod();
            boolean authorized="Bearer server-secret".equals(exchange.getRequestHeaders().getFirst("Authorization"));
            if(!authorized)auth.incrementAndGet();
            byte[] reply="{}".getBytes();int code=200;
            if(!authorized)code=401;
            else if(path.equals("/v1/uploads")&&method.equals("POST"))code=201;
            else if(path.equals("/v1/uploads/"+id)&&method.equals("GET"))reply=("{\"state\":\""+(finalize.get()>0?"finalized":"receiving")+"\",\"parts\":"+(stored[0]?"[{\"index\":0,\"sha256\":\""+sha+"\"}]":"[]")+"}").getBytes();
            else if(path.endsWith("/parts/0")&&method.equals("PUT")) {
                assertEquals(sha,exchange.getRequestHeaders().getFirst("X-Part-Sha256"));
                assertArrayEquals(bytes,exchange.getRequestBody().readAllBytes());
                code=put.incrementAndGet()==1?503:201;
                if(code==201)stored[0]=true;
            }
            else if(path.endsWith("/finalize")&&method.equals("POST")) {finalize.incrementAndGet();reply="{\"state\":\"finalized\"}".getBytes();}
            else if(path.equals("/v1/uploads/"+id)&&method.equals("DELETE"))deletes.incrementAndGet();
            else if(path.equals("/v1/process"))process.incrementAndGet();
            else code=404;
            exchange.sendResponseHeaders(code,reply.length);try(var out=exchange.getResponseBody()){out.write(reply);}
        });
        server.start();
        try {
            var relay=new RunpodUploadRelay(db,root,URI.create("http://127.0.0.1:"+server.getAddress().getPort()),"server-secret",HttpClient.newHttpClient());
            relay.tick();assertEquals("IllegalStateException",relay.lastError());assertEquals(0,finalize.get());
            relay.tick();assertEquals(2,put.get());assertEquals(0,finalize.get());
            row.put("state","finalized");
            relay.tick();relay.tick();
            assertEquals(1,finalize.get());assertEquals(0,process.get());assertEquals(0,auth.get());
            var rejected=new RunpodUploadRelay(db,root,URI.create("http://127.0.0.1:"+server.getAddress().getPort()),"wrong",HttpClient.newHttpClient());
            rejected.tick();
            assertEquals("IllegalStateException",rejected.lastError());
            assertEquals(1,auth.get());assertEquals(1,finalize.get());
            row.put("purged_at",new java.sql.Timestamp(System.currentTimeMillis()));
            relay.tick();relay.tick();relay.tick();
            assertEquals(1,deletes.get());
        } finally {server.stop(0);}
    }

    @Test void productionConstructorRejectsPlainHttpAndMissingSecret() {
        JdbcTemplate db=mock(JdbcTemplate.class);
        assertThrows(IllegalArgumentException.class,() -> new RunpodUploadRelay(db,root.toString(),"http://127.0.0.1:1234","server-secret"));
        assertThrows(IllegalArgumentException.class,() -> new RunpodUploadRelay(db,root.toString(),"https://example.com",""));
    }
}
