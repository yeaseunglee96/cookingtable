package com.robotable.app;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import static org.junit.jupiter.api.Assertions.*;
class StepReaderOpenAiTest {
 @Test void sendsImagesAndTracksActualModel() throws Exception {
  var body=new AtomicReference<String>(); var auth=new AtomicReference<String>();
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/v1/chat/completions", e->{body.set(new String(e.getRequestBody().readAllBytes(),StandardCharsets.UTF_8)); auth.set(e.getRequestHeaders().getFirst("Authorization")); byte[] result=("data: {\"model\":\"actual\",\"choices\":[{\"delta\":{\"content\":\"{}\"},\"finish_reason\":\"stop\"}],\"usage\":{\"prompt_tokens\":12,\"completion_tokens\":4}}\n\ndata: [DONE]\n\n").getBytes(StandardCharsets.UTF_8); e.getResponseHeaders().set("Content-Type","text/event-stream"); e.sendResponseHeaders(200,result.length); e.getResponseBody().write(result); e.close();}); server.start();
  try { var answer=StepReader.openai("http://127.0.0.1:"+server.getAddress().getPort()+"/v1","secret","requested").ask(List.of(new byte[]{1,2,3}),"지시문"); assertEquals("actual",answer.model()); assertEquals(12,answer.input()); assertEquals(4,answer.output()); assertEquals("Bearer secret",auth.get()); assertTrue(body.get().contains("data:image/jpeg;base64,AQID")); assertTrue(body.get().contains("지시문")); } finally {server.stop(0);}
 }
 @Test void upstreamFailureIsAnError() throws Exception {
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0); server.createContext("/v1/chat/completions",e->{e.sendResponseHeaders(503,-1);e.close();}); server.start();
  try {var model=StepReader.openai("http://127.0.0.1:"+server.getAddress().getPort()+"/v1","key","model"); assertThrows(java.io.IOException.class,()->model.ask(List.of(),"test"));} finally {server.stop(0);}
 }
 @Test void buildIdentityIncludesBackendAndAdapter() throws Exception {
  var old = new StepReader(null,null,null,false,"","same","medium",160,3,20,0,0,0,"", "anthropic","","","none",1,192);
  var one = new StepReader(null,null,null,false,"","same","medium",160,3,20,0,0,0,"", "openai","","","sha-one",1,192);
  var two = new StepReader(null,null,null,false,"","same","medium",160,3,20,0,0,0,"", "openai","","","sha-two",1,192);
  assertNotEquals(old.buildId, one.buildId); assertNotEquals(one.buildId, two.buildId);
 }
 @Test void oneSecondRejectsLongOrSubsampledVideos() throws Exception {
  var reader = new StepReader(null,null,null,true,"","q27","medium",160,3,20,0,0,0,"", "openai","http://127.0.0.1/v1","key","adapter",1,192);
  var times = java.util.stream.IntStream.range(0,180).boxed().toList();
  var frames = java.util.Collections.<org.springframework.web.multipart.MultipartFile>nCopies(180, null);
  assertDoesNotThrow(() -> reader.checkRequest(180,times,frames,1));
  assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> reader.checkRequest(180,times,frames,3));
  var tooManyTimes = java.util.stream.IntStream.range(0,193).boxed().toList();
  var tooManyFrames = java.util.Collections.<org.springframework.web.multipart.MultipartFile>nCopies(193, null);
  assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> reader.checkRequest(193,tooManyTimes,tooManyFrames,1));
 }
 @Test void springSettingsReachStreamingClientAndSamplingLimits() {
  try (var context = context(java.util.Map.of("READ_OPENAI_TIMEOUT_S","91", "READ_OPENAI_MAX_TOKENS","23456", "READ_OPENAI_MAX_FRAMES","1560"))) {
   var reader = context.getBean(StepReader.class);
   var client = org.springframework.test.util.ReflectionTestUtils.getField(reader,"client");
   assertInstanceOf(OpenAiCompatModel.class,client);
   assertEquals(java.time.Duration.ofSeconds(91),org.springframework.test.util.ReflectionTestUtils.getField(client,"timeout"));
   assertEquals(23456,org.springframework.test.util.ReflectionTestUtils.getField(client,"maxTokens"));
   var times = java.util.stream.IntStream.range(0,1560).boxed().toList();
   var frames = java.util.Collections.<org.springframework.web.multipart.MultipartFile>nCopies(1560,null);
   assertDoesNotThrow(() -> reader.checkRequest(1560,times,frames,1));
   assertThrows(org.springframework.web.server.ResponseStatusException.class, () -> reader.checkRequest(1560,times,frames,3));
  }
 }
 @Test void springDefaultsAllowOneHourAndUseLongOutputSettings() {
  try (var context = context(java.util.Map.of())) {
   var reader = context.getBean(StepReader.class);
   var client = org.springframework.test.util.ReflectionTestUtils.getField(reader,"client");
   assertEquals(3600,org.springframework.test.util.ReflectionTestUtils.getField(reader,"maxFrames"));
   assertEquals(1,org.springframework.test.util.ReflectionTestUtils.getField(reader,"sampleEvery"));
   assertEquals(java.time.Duration.ofSeconds(1800),org.springframework.test.util.ReflectionTestUtils.getField(client,"timeout"));
   assertEquals(48000,org.springframework.test.util.ReflectionTestUtils.getField(client,"maxTokens"));
  }
 }
 @Test void springRejectsInvalidPodSettings() {
  for (var property : java.util.List.of(
    java.util.Map.of("READ_OPENAI_TIMEOUT_S","0"), java.util.Map.of("READ_OPENAI_TIMEOUT_S","3601"),
    java.util.Map.of("READ_OPENAI_MAX_TOKENS","0"), java.util.Map.of("READ_OPENAI_MAX_TOKENS","48001"),
    java.util.Map.of("READ_OPENAI_MAX_FRAMES","3601"), java.util.Map.of("READ_OPENAI_MAX_FRAMES","0"),
    java.util.Map.of("READ_OPENAI_EVERY","0"), java.util.Map.of("READ_OPENAI_EVERY","2"),
    java.util.Map.of("READ_OPENAI_EVERY","4"))) {
   assertThrows(org.springframework.beans.BeansException.class, () -> { try(var ignored=context(property)) {} });
  }
 }
 private static org.springframework.context.annotation.AnnotationConfigApplicationContext context(java.util.Map<String,String> overrides) {
  var context = new org.springframework.context.annotation.AnnotationConfigApplicationContext();
  var properties = new java.util.HashMap<String,Object>();
  properties.putAll(java.util.Map.of("READ_ENABLED","true", "READ_BACKEND","openai", "READ_BASE_URL","http://127.0.0.1/v1", "READ_API_KEY","key", "READ_MODEL","requested", "READ_GUEST_SALT","test-salt"));
  properties.putAll(overrides);
  context.getEnvironment().getPropertySources().addFirst(new org.springframework.core.env.MapPropertySource("시험 설정",properties));
  context.registerBean(org.springframework.jdbc.core.JdbcTemplate.class, () -> org.mockito.Mockito.mock(org.springframework.jdbc.core.JdbcTemplate.class));
  context.registerBean(AppApi.class, () -> org.mockito.Mockito.mock(AppApi.class));
  context.registerBean(org.springframework.transaction.PlatformTransactionManager.class, () -> org.mockito.Mockito.mock(org.springframework.transaction.PlatformTransactionManager.class));
  context.register(StepReader.class);
  try { context.refresh(); return context; } catch(RuntimeException ex) { context.close(); throw ex; }
 }

}
