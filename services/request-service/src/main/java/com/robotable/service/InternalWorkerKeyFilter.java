package com.robotable.service;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.List;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/** Loopback-only worker authentication for the production internal attempt API. */
@Component @Profile("prod-jwt")
final class InternalWorkerKeyFilter extends OncePerRequestFilter {
    private final byte[] keyDigest;
    private final boolean enabled;
    InternalWorkerKeyFilter(@Value("${service.internal-key:}") String key,
                            @Value("${service.recipe-steps-enabled:false}") boolean enabled) {
        this.keyDigest=key.isBlank()?null:sha(key);this.enabled=enabled;
    }
    private static byte[] sha(String s) {
        try{return MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));}
        catch(NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }
    @Override protected boolean shouldNotFilter(HttpServletRequest request) {
        String path=request.getServletPath();
        return !path.startsWith("/internal/v1/requests/")&&!path.startsWith("/internal/v1/attempts/");
    }
    @Override protected void doFilterInternal(HttpServletRequest request,HttpServletResponse response,FilterChain chain)
            throws ServletException,IOException {
        if(!enabled||keyDigest==null){chain.doFilter(request,response);return;}
        String remote=request.getRemoteAddr();
        if(!"127.0.0.1".equals(remote)&&!"::1".equals(remote)&&!"0:0:0:0:0:0:0:1".equals(remote)){
            response.sendError(403);return;
        }
        String presented=request.getHeader("X-Internal-Key");
        if(presented==null||!MessageDigest.isEqual(keyDigest,sha(presented))){response.sendError(401);return;}
        var auth=new UsernamePasswordAuthenticationToken("recipe-internal-worker",null,
            List.of(new SimpleGrantedAuthority("ROLE_WORKER")));
        SecurityContextHolder.getContext().setAuthentication(auth);
        try {chain.doFilter(request,response);}finally{SecurityContextHolder.clearContext();}
    }
}
