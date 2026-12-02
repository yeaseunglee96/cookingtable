package com.robotable.app;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.server.ResponseStatusException;

/** 합성 키·참여자만 사용한다. 실제 DB·Google·운영 키는 사용하지 않는다. */
class DashboardParticipationTest {
    static final String KEY = "fixture_dashboard_key_012345678901234567890123456789";
    static final String ORIGIN = "https://dashboard.example.test";
    @TempDir Path directory;
    ParticipationAdmin delegate;
    DashboardParticipation endpoint;
    Path keyFile;

    @BeforeEach void setup() throws Exception {
        keyFile = directory.resolve("key"); Files.writeString(keyFile, KEY);
        delegate = mock(ParticipationAdmin.class);
        endpoint = new DashboardParticipation(delegate, keyFile.toString(), ORIGIN);
    }

    MockHttpServletRequest request() {
        var r = new MockHttpServletRequest(); r.setRemoteAddr("127.0.0.1");
        r.addHeader(DashboardParticipation.KEY_HEADER, KEY);
        r.addHeader(DashboardParticipation.ACTOR_HEADER, "operator"); return r;
    }
    void denied(MockHttpServletRequest r, boolean change) {
        var error = assertThrows(ResponseStatusException.class, () -> {
            if (change) endpoint.select(r, UUID.randomUUID(), null); else endpoint.overview(r);
        });
        assertEquals(403, error.getStatusCode().value()); verifyNoInteractions(delegate);
    }

    @Test void unconfiguredRefusesWithoutReadingApplicants() {
        var closed = new DashboardParticipation(delegate, "", "");
        assertEquals(503, assertThrows(ResponseStatusException.class, () -> closed.overview(request())).getStatusCode().value());
        verifyNoInteractions(delegate);
    }
    @Test void validLoopbackKeyReadsExistingPrivacyAwareOverview() throws Exception {
        var body = Map.<String,Object>of("registrations", java.util.List.of(Map.of("name", "합성 참여자", "phone", "010-0000-0000")));
        var response = ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(body);
        when(delegate.overview("dashboard-basic:operator")).thenReturn(response);
        assertSame(response, endpoint.overview(request()));
        verify(delegate).overview("dashboard-basic:operator");
    }
    @Test void wrongMissingAndDuplicateKeysRefuse() {
        var r = request(); r.removeHeader(DashboardParticipation.KEY_HEADER); denied(r,false);
        r=request(); r.removeHeader(DashboardParticipation.KEY_HEADER); r.addHeader(DashboardParticipation.KEY_HEADER,"forged"); denied(r,false);
        r=request(); r.addHeader(DashboardParticipation.KEY_HEADER, KEY); denied(r,false);
    }
    @Test void externalPeerCannotSpoofLoopbackWithForwardingHeaders() {
        var r=request();r.setRemoteAddr("203.0.113.7");r.addHeader("X-Forwarded-For","127.0.0.1");denied(r,false);
    }
    @Test void actorAndCrossSiteRequestsAreRejected() {
        var r=request();r.removeHeader(DashboardParticipation.ACTOR_HEADER);denied(r,false);
        r=request();r.removeHeader(DashboardParticipation.ACTOR_HEADER);r.addHeader(DashboardParticipation.ACTOR_HEADER,"operator\nforged");denied(r,false);
        r=request();r.addHeader("Origin","https://other.example.test");denied(r,false);
        r=request();r.addHeader("Sec-Fetch-Site","cross-site");denied(r,false);
    }
    @Test void mutationRequiresExactOriginAndJson() {
        var r=request();r.setContentType("application/json");denied(r,true);
        r=request();r.setContentType("application/json");r.addHeader("Origin","null");denied(r,true);
        r=request();r.setContentType("application/json");r.addHeader("Origin",ORIGIN+"/");denied(r,true);
        r=request();r.addHeader("Origin",ORIGIN);r.setContentType("text/plain");
        var bad=r;assertEquals(415,assertThrows(ResponseStatusException.class,()->endpoint.cancel(bad,UUID.randomUUID(),null)).getStatusCode().value());
        verifyNoInteractions(delegate);
    }
    @Test void selectionAndCancellationUseExistingTransactionalBeanAndBasicActor() {
        var r=request();r.addHeader("Origin",ORIGIN);r.setContentType("application/json;charset=UTF-8");
        var id=UUID.randomUUID();var in=new ParticipationAdmin.SelectionIn("rating",UUID.randomUUID(),"합성 자료의 수정 근거 확인");
        endpoint.select(r,id,in);verify(delegate).select("dashboard-basic:operator",id,in);
        var cancel=new ParticipationAdmin.CancelIn("합성 자료의 선정 취소 사유");
        endpoint.cancel(r,id,cancel);verify(delegate).cancel("dashboard-basic:operator",id,cancel);
    }
    @Test void httpErrorsAreNoStoreAndNeverEchoCredentials() throws Exception {
        var mvc=MockMvcBuilders.standaloneSetup(endpoint).build();
        mvc.perform(get("/internal/dashboard/v1/participation").with(r->{r.setRemoteAddr("127.0.0.1");return r;}))
            .andExpect(status().isForbidden()).andExpect(header().string("Cache-Control","no-store"))
            .andExpect(content().string(org.hamcrest.Matchers.not(org.hamcrest.Matchers.containsString(KEY))));
        mvc.perform(put("/internal/dashboard/v1/participation")) .andExpect(status().isMethodNotAllowed());
    }
    @Test void publicAdminEndpointDoesNotAcceptInternalHeadersInsteadOfItsOwnAuthorization() throws Exception {
        var db=mock(JdbcTemplate.class);
        var publicEndpoint=new ParticipationAdmin(db,mock(ParticipationContactCrypto.class));
        var caller=new Caller();caller.mode="none";
        var mvc=MockMvcBuilders.standaloneSetup(publicEndpoint).setCustomArgumentResolvers(caller).build();
        mvc.perform(get("/api/app/v1/admin/participation")
            .header(DashboardParticipation.KEY_HEADER,KEY).header(DashboardParticipation.ACTOR_HEADER,"operator")
            .header("Authorization","Basic Zml4dHVyZTpmaXh0dXJl")) .andExpect(status().isUnauthorized());
        caller.mode="dev-header";caller.devAdmins="admin";
        mvc.perform(get("/api/app/v1/admin/participation").header("X-Owner-Id","ordinary-user")
            .header(DashboardParticipation.KEY_HEADER,KEY)) .andExpect(status().isForbidden());
        verifyNoInteractions(db);
    }
    @Test void invalidKeyOrOriginCannotEnableProxy() throws Exception {
        Files.writeString(keyFile,"too-short");
        assertThrows(IllegalStateException.class,()->new DashboardParticipation(delegate,keyFile.toString(),ORIGIN));
        Files.writeString(keyFile,KEY);
        for(String origin:java.util.List.of("https://dashboard.example.test/","https://user@dashboard.example.test","https://dashboard.example.test/?next=x","http://outside.example.test"))
            assertThrows(IllegalStateException.class,()->new DashboardParticipation(delegate,keyFile.toString(),origin));
    }
    @Test void deploymentEnvironmentNamesResolveWithoutChangingSharedApplicationProperties() throws Exception {
        try(var context=new org.springframework.context.annotation.AnnotationConfigApplicationContext()) {
            context.getEnvironment().getPropertySources().addFirst(new org.springframework.core.env.MapPropertySource("fixture",
                Map.of("APP_DASHBOARD_KEY_FILE",keyFile.toString(),"APP_DASHBOARD_PUBLIC_ORIGIN",ORIGIN)));
            context.registerBean(ParticipationAdmin.class,()->delegate);
            context.register(DashboardParticipation.class);context.refresh();
            context.getBean(DashboardParticipation.class).overview(request());
            verify(delegate).overview("dashboard-basic:operator");
        }
    }
}
