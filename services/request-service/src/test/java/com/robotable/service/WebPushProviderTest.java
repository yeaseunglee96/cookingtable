package com.robotable.service;

import com.sun.net.httpserver.HttpServer;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.interfaces.ECPrivateKey;
import java.security.interfaces.ECPublicKey;
import java.security.spec.*;
import java.time.Duration;
import java.util.Arrays;
import java.util.Base64;
import java.util.concurrent.atomic.AtomicReference;
import javax.crypto.Cipher;
import javax.crypto.KeyAgreement;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;

/** S15P31E109-941: local HTTP only; never sends to Apple, Google or Mozilla. */
class WebPushProviderTest {
    static final Base64.Encoder B64=Base64.getUrlEncoder().withoutPadding();
    static final Base64.Decoder B64D=Base64.getUrlDecoder();

    static KeyPair p256() throws Exception {
        var g=KeyPairGenerator.getInstance("EC");g.initialize(new ECGenParameterSpec("secp256r1"));return g.generateKeyPair();
    }
    static String rawPrivate(KeyPair k) {
        byte[] b=((ECPrivateKey)k.getPrivate()).getS().toByteArray(), out=new byte[32];
        if(b.length>32) b=Arrays.copyOfRange(b,b.length-32,b.length);
        System.arraycopy(b,0,out,32-b.length,b.length);
        return B64.encodeToString(out);
    }
    static PrivateKey privateFromRaw(String d) throws Exception {
        var params=AlgorithmParameters.getInstance("EC");params.init(new ECGenParameterSpec("secp256r1"));
        return KeyFactory.getInstance("EC").generatePrivate(new ECPrivateKeySpec(new BigInteger(1,B64D.decode(d)),params.getParameterSpec(ECParameterSpec.class)));
    }
    static byte[] hmac(byte[] key,byte[] data) throws Exception {
        var mac=Mac.getInstance("HmacSHA256");mac.init(new SecretKeySpec(key,"HmacSHA256"));return mac.doFinal(data);
    }
    /** The browser side of RFC 8291, written separately from the sender so a shared mistake cannot hide. */
    static byte[] decrypt(byte[] body,PrivateKey uaPrivate,byte[] uaPublic,byte[] auth) throws Exception {
        var in=ByteBuffer.wrap(body);
        byte[] salt=new byte[16];in.get(salt);
        assertEquals(4096,in.getInt());
        int idlen=in.get()&0xff;assertEquals(65,idlen);
        byte[] asPublic=new byte[idlen];in.get(asPublic);
        byte[] sealed=new byte[in.remaining()];in.get(sealed);
        var ka=KeyAgreement.getInstance("ECDH");ka.init(uaPrivate);ka.doPhase(WebPushProvider.publicFromRaw(asPublic),true);
        byte[] ikm=hmac(hmac(auth,ka.generateSecret()),cat("WebPush: info".getBytes(StandardCharsets.US_ASCII),new byte[]{0},uaPublic,asPublic,new byte[]{1}));
        byte[] prk=hmac(salt,ikm);
        byte[] cek=Arrays.copyOf(hmac(prk,cat("Content-Encoding: aes128gcm".getBytes(StandardCharsets.US_ASCII),new byte[]{0,1})),16);
        byte[] nonce=Arrays.copyOf(hmac(prk,cat("Content-Encoding: nonce".getBytes(StandardCharsets.US_ASCII),new byte[]{0,1})),12);
        var c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,new SecretKeySpec(cek,"AES"),new GCMParameterSpec(128,nonce));
        byte[] plain=c.doFinal(sealed);
        assertEquals(2,plain[plain.length-1]); // last-record delimiter
        return Arrays.copyOf(plain,plain.length-1);
    }
    static byte[] cat(byte[]... parts) {
        int n=0;for(byte[] p:parts)n+=p.length;
        var b=ByteBuffer.allocate(n);for(byte[] p:parts)b.put(p);return b.array();
    }

    /** RFC 8291 Appendix A: the published example must come out byte for byte. */
    @Test void rfc8291WorkedExample() throws Exception {
        byte[] uaPublic=B64D.decode("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4");
        byte[] asPublic=B64D.decode("BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8");
        var sender=new KeyPair(WebPushProvider.publicFromRaw(asPublic),privateFromRaw("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"));
        byte[] out=WebPushProvider.encrypt("When I grow up, I want to be a watermelon".getBytes(StandardCharsets.US_ASCII),uaPublic,
            B64D.decode("BTBZMqHH6r4Tts7J_aSIgg"),B64D.decode("DGv6ra1nlYgDCS1FRnbzlw"),sender);
        assertEquals("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN",B64.encodeToString(out));
        assertArrayEquals("When I grow up, I want to be a watermelon".getBytes(StandardCharsets.US_ASCII),
            decrypt(out,privateFromRaw("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"),uaPublic,B64D.decode("BTBZMqHH6r4Tts7J_aSIgg")));
    }

    @Test void onlyKnownPushServicesAndWellFormedKeys() throws Exception {
        assertTrue(WebPushProvider.allowedEndpoint("https://web.push.apple.com/QGuQyavXutnMH"));
        assertTrue(WebPushProvider.allowedEndpoint("https://fcm.googleapis.com/fcm/send/abc"));
        assertTrue(WebPushProvider.allowedEndpoint("https://updates.push.services.mozilla.com/wpush/v2/x"));
        assertFalse(WebPushProvider.allowedEndpoint("http://web.push.apple.com/x"));                 // not https
        assertFalse(WebPushProvider.allowedEndpoint("https://evilpush.apple.com.example.org/x"));   // look-alike
        assertFalse(WebPushProvider.allowedEndpoint("https://127.0.0.1/x"));
        assertFalse(WebPushProvider.allowedEndpoint("https://fcm.googleapis.com:8443/x"));
        assertFalse(WebPushProvider.allowedEndpoint("https://user@web.push.apple.com/x"));
        assertFalse(WebPushProvider.allowedEndpoint(null));
        var ua=p256();
        String key=B64.encodeToString(WebPushProvider.rawPublic((ECPublicKey)ua.getPublic()));
        assertTrue(WebPushProvider.validKeys(key,B64.encodeToString(new byte[16])));
        assertFalse(WebPushProvider.validKeys(key,B64.encodeToString(new byte[15])));
        byte[] offCurve=B64D.decode(key);offCurve[64]^=1;
        assertFalse(WebPushProvider.validKeys(B64.encodeToString(offCurve),B64.encodeToString(new byte[16])));
        assertFalse(WebPushProvider.validKeys("not base64!",B64.encodeToString(new byte[16])));
    }

    @Test void offByDefaultAndBadKeysStopStartup() throws Exception {
        var off=new WebPushProvider(false,"","","",Duration.ofSeconds(1),HttpClient.newHttpClient(),false);
        assertFalse(off.configured());
        assertEquals("web_push_disabled",assertThrows(ExpoPushProvider.SendFailure.class,()->off.send("https://web.push.apple.com/x","k","a","r")).code);
        var a=p256();var b=p256();
        String pubA=B64.encodeToString(WebPushProvider.rawPublic((ECPublicKey)a.getPublic()));
        assertEquals("web_push_key_pair_mismatch",assertThrows(IllegalStateException.class,
            ()->new WebPushProvider(true,pubA,rawPrivate(b),"mailto:team@example.invalid",Duration.ofSeconds(1),HttpClient.newHttpClient(),false)).getMessage());
        assertEquals("web_push_key_invalid",assertThrows(IllegalStateException.class,
            ()->new WebPushProvider(true,"short",rawPrivate(a),"mailto:team@example.invalid",Duration.ofSeconds(1),HttpClient.newHttpClient(),false)).getMessage());
        assertEquals("web_push_subject_invalid",assertThrows(IllegalStateException.class,
            ()->new WebPushProvider(true,pubA,rawPrivate(a),"team",Duration.ofSeconds(1),HttpClient.newHttpClient(),false)).getMessage());
    }

    @Test void encryptedRequestVapidHeadersAndStatusClassification() throws Exception {
        var vapid=p256();
        String vapidPublic=B64.encodeToString(WebPushProvider.rawPublic((ECPublicKey)vapid.getPublic()));
        var ua=p256();
        byte[] uaPublic=WebPushProvider.rawPublic((ECPublicKey)ua.getPublic());
        byte[] auth=new byte[16];new SecureRandom().nextBytes(auth);
        var status=new AtomicReference<>(201);
        var body=new AtomicReference<byte[]>();
        var authorization=new AtomicReference<String>();
        var encoding=new AtomicReference<String>();
        var topic=new AtomicReference<String>();
        var ttl=new AtomicReference<String>();
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        server.createContext("/push/",exchange->{
            authorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            encoding.set(exchange.getRequestHeaders().getFirst("Content-Encoding"));
            topic.set(exchange.getRequestHeaders().getFirst("Topic"));
            ttl.set(exchange.getRequestHeaders().getFirst("TTL"));
            body.set(exchange.getRequestBody().readAllBytes());
            exchange.sendResponseHeaders(status.get(),-1);exchange.close();
        });
        server.start();
        try {
            String endpoint="http://127.0.0.1:"+server.getAddress().getPort()+"/push/sub-1";
            var provider=new WebPushProvider(true,vapidPublic,rawPrivate(vapid),"https://k15e109.p.ssafy.io/app/",Duration.ofSeconds(2),HttpClient.newHttpClient(),true);
            assertTrue(provider.configured());
            assertEquals(vapidPublic,provider.publicKey());
            String request="00000000-0000-0000-0000-0000000000a1";
            provider.send(endpoint,B64.encodeToString(uaPublic),B64.encodeToString(auth),request);

            assertEquals("aes128gcm",encoding.get());
            assertEquals("86400",ttl.get());
            assertEquals(WebPushProvider.topic(request),topic.get());
            assertTrue(topic.get().matches("[A-Za-z0-9_-]{1,32}"));
            // The browser can read it, and it says only "done" plus where to look.
            var payload=JsonMapper.builder().build().readTree(decrypt(body.get(),ua.getPrivate(),uaPublic,auth));
            // S15P31E109-954: a finished analysis opens the step check (open=steps); the screen still asks the server first
            assertEquals("요리 단계 나누기가 끝났어요",payload.path("title").asText());
            assertEquals(request,payload.path("request_id").asText());
            assertEquals("/app/analysis-status?requestId="+request+"&open=steps",payload.path("url").asText());
            assertEquals(4,payload.size());

            // Authorization: vapid t=<ES256 JWT for this origin>, k=<our public key>
            var m=java.util.regex.Pattern.compile("vapid t=([^,]+), k=(.+)").matcher(authorization.get());
            assertTrue(m.matches());
            assertEquals(vapidPublic,m.group(2));
            String[] jwt=m.group(1).split("\\.");
            assertEquals(3,jwt.length);
            var claims=JsonMapper.builder().build().readTree(B64D.decode(jwt[1]));
            assertEquals("http://127.0.0.1:"+server.getAddress().getPort(),claims.path("aud").asText());
            assertEquals("https://k15e109.p.ssafy.io/app/",claims.path("sub").asText());
            long left=claims.path("exp").asLong()-System.currentTimeMillis()/1000;
            assertTrue(left>11*3600&&left<=12*3600);
            var verify=Signature.getInstance("SHA256withECDSAinP1363Format");
            verify.initVerify(vapid.getPublic());verify.update((jwt[0]+"."+jwt[1]).getBytes(StandardCharsets.US_ASCII));
            assertTrue(verify.verify(B64D.decode(jwt[2])));

            String p=B64.encodeToString(uaPublic), a=B64.encodeToString(auth);
            status.set(410);
            assertEquals(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request)).kind);
            status.set(404);
            assertEquals(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request)).kind);
            status.set(429);
            assertEquals(ExpoPushProvider.FailureKind.RETRYABLE,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request)).kind);
            status.set(503);
            assertEquals(ExpoPushProvider.FailureKind.RETRYABLE,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request)).kind);
            status.set(403);
            var forbidden=assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request));
            assertEquals(ExpoPushProvider.FailureKind.PERMANENT,forbidden.kind);
            assertEquals("http_403",forbidden.code);
            status.set(408);
            assertEquals(ExpoPushProvider.FailureKind.AMBIGUOUS,assertThrows(ExpoPushProvider.SendFailure.class,()->provider.send(endpoint,p,a,request)).kind);
        } finally { server.stop(0); }
        // Outside tests a local or unknown host is refused before any request is made.
        var real=new WebPushProvider(true,vapidPublic,rawPrivate(vapid),"https://k15e109.p.ssafy.io/app/",Duration.ofSeconds(1),HttpClient.newHttpClient(),false);
        assertEquals("web_push_endpoint_refused",assertThrows(ExpoPushProvider.SendFailure.class,
            ()->real.send("https://127.0.0.1/push",B64.encodeToString(uaPublic),B64.encodeToString(auth),"r")).code);
    }
}
