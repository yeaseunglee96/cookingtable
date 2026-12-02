package com.robotable.service;

import static org.junit.jupiter.api.Assertions.*;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.security.core.context.SecurityContextHolder;

class InternalWorkerKeyFilterTest {
    @Test void onlyLoopbackWithServerKeyReceivesWorkerIdentity() throws Exception {
        var filter=new InternalWorkerKeyFilter("server-only-key",true);
        var request=new MockHttpServletRequest("POST","/internal/v1/requests/next");
        request.setServletPath("/internal/v1/requests/next");request.setRemoteAddr("127.0.0.1");
        var response=new MockHttpServletResponse();var seen=new AtomicReference<String>();
        filter.doFilter(request,response,(req,res) -> seen.set(SecurityContextHolder.getContext().getAuthentication().getName()));
        assertEquals(401,response.getStatus());assertNull(seen.get());
        request.addHeader("X-Internal-Key","server-only-key");response=new MockHttpServletResponse();
        filter.doFilter(request,response,(req,res) -> seen.set(SecurityContextHolder.getContext().getAuthentication().getName()));
        assertEquals("recipe-internal-worker",seen.get());assertEquals(200,response.getStatus());
        assertNull(SecurityContextHolder.getContext().getAuthentication());
        request.setRemoteAddr("192.0.2.1");response=new MockHttpServletResponse();seen.set(null);
        filter.doFilter(request,response,(req,res) -> seen.set("unexpected"));
        assertEquals(403,response.getStatus());assertNull(seen.get());
    }
}
