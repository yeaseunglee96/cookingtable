package com.robotable.service;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.math.BigInteger;
import java.net.URI;
import java.net.http.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.interfaces.ECPublicKey;
import java.security.spec.*;
import java.time.Duration;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import javax.crypto.Cipher;
import javax.crypto.KeyAgreement;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/**
 * S15P31E109-941: standard Web Push (RFC 8030) for the web app added to an iPhone Home Screen.
 * The payload is encrypted for the browser (RFC 8291, aes128gcm) and the request is signed with this
 * server's VAPID key (RFC 8292). JDK crypto only: no extra dependency. A 201 from the push service means it
 * accepted the message; like an Expo ticket it is not proof that the phone showed it.
 */
@Component
final class WebPushProvider implements AnalysisNotifications.WebSender {
    /** Push services of Safari/iOS, Chrome, Firefox and Edge. Subscriptions elsewhere are refused at registration. */
    static final List<String> PUSH_HOST_SUFFIXES=List.of(".push.apple.com","fcm.googleapis.com",".push.services.mozilla.com",".notify.windows.com");
    private static final JsonMapper JSON=JsonMapper.builder().build();
    private static final Base64.Encoder B64=Base64.getUrlEncoder().withoutPadding();
    private static final Base64.Decoder B64D=Base64.getUrlDecoder();
    private static final int RECORD_SIZE=4096;
    private static final ECParameterSpec P256;
    static {
        try {
            var params=AlgorithmParameters.getInstance("EC");
            params.init(new ECGenParameterSpec("secp256r1"));
            P256=params.getParameterSpec(ECParameterSpec.class);
        } catch(GeneralSecurityException e) { throw new ExceptionInInitializerError(e); }
    }

    private final boolean enabled;
    private final String publicKey;          // base64url, 65-byte uncompressed point, given to browsers as applicationServerKey
    private final PrivateKey privateKey;
    private final String subject;
    private final Duration timeout;
    private final HttpClient http;
    private final boolean allowAnyHostForTest;

    @Autowired WebPushProvider(@Value("${service.web-push-enabled:false}") boolean enabled,
                    @Value("${service.web-push-public-key:}") String publicKey,
                    @Value("${service.web-push-private-key:}") String privateKey,
                    @Value("${service.web-push-subject:https://k15e109.p.ssafy.io/app/}") String subject,
                    @Value("${service.web-push-timeout-ms:10000}") long timeoutMs) {
        // Never follow redirects: the endpoint host was checked at registration.
        this(enabled,publicKey,privateKey,subject,Duration.ofMillis(timeoutMs),
             HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).followRedirects(HttpClient.Redirect.NEVER).build(),false);
    }
    WebPushProvider(boolean enabled,String publicKey,String privateKey,String subject,Duration timeout,HttpClient http,boolean allowAnyHostForTest) {
        if(timeout.isZero()||timeout.isNegative()||timeout.compareTo(Duration.ofSeconds(60))>0)
            throw new IllegalArgumentException("web_push_timeout_invalid");
        this.enabled=enabled;this.timeout=timeout;this.http=http;this.allowAnyHostForTest=allowAnyHostForTest;
        this.subject=subject==null?"":subject.strip();
        if(!enabled) { this.publicKey="";this.privateKey=null;return; }
        // A switched-on sender with a broken key must stop startup, not fail every notification quietly.
        if(!(this.subject.startsWith("mailto:")||this.subject.startsWith("https://"))) throw new IllegalStateException("web_push_subject_invalid");
        try {
            byte[] pub=B64D.decode(publicKey==null?"":publicKey.strip());
            byte[] priv=B64D.decode(privateKey==null?"":privateKey.strip());
            if(pub.length!=65||pub[0]!=4||priv.length!=32) throw new IllegalStateException("web_push_key_invalid");
            this.privateKey=KeyFactory.getInstance("EC").generatePrivate(new ECPrivateKeySpec(new BigInteger(1,priv),P256));
            PublicKey check=publicFromRaw(pub);
            byte[] probe="vapid-key-pair-check".getBytes(StandardCharsets.US_ASCII);
            var signer=Signature.getInstance("SHA256withECDSAinP1363Format");signer.initSign(this.privateKey);signer.update(probe);
            var verifier=Signature.getInstance("SHA256withECDSAinP1363Format");verifier.initVerify(check);verifier.update(probe);
            if(!verifier.verify(signer.sign())) throw new IllegalStateException("web_push_key_pair_mismatch");
            this.publicKey=B64.encodeToString(pub);
        } catch(IllegalStateException e) { throw e; }
          catch(Exception e) { throw new IllegalStateException("web_push_key_invalid"); }
    }

    @Override public boolean configured() { return enabled; }
    /** Shown to the web app so it can subscribe; empty when Web Push is off. */
    String publicKey() { return publicKey; }

    static boolean allowedEndpoint(String endpoint) {
        if(endpoint==null||endpoint.length()>1024) return false;
        try {
            URI uri=new URI(endpoint);
            String host=uri.getHost();
            if(!"https".equals(uri.getScheme())||host==null||uri.getUserInfo()!=null||(uri.getPort()!=-1&&uri.getPort()!=443)) return false;
            String h=host.toLowerCase(java.util.Locale.ROOT);
            return PUSH_HOST_SUFFIXES.stream().anyMatch(s->s.startsWith(".")?h.endsWith(s):h.equals(s));
        } catch(Exception e) { return false; }
    }
    /** p256dh: the browser's 65-byte public key; auth: its 16-byte secret. Both base64url. */
    static boolean validKeys(String p256dh,String auth) {
        try {
            byte[] key=B64D.decode(p256dh), secret=B64D.decode(auth);
            if(key.length!=65||key[0]!=4||secret.length!=16) return false;
            publicFromRaw(key); // also rejects a point that is not on the curve
            return true;
        } catch(Exception e) { return false; }
    }

    @Override public void send(String endpoint,String p256dh,String auth,String requestId) throws ExpoPushProvider.SendFailure { send(endpoint,p256dh,auth,requestId,"ready"); }
    @Override public void send(String endpoint,String p256dh,String auth,String requestId,String kind) throws ExpoPushProvider.SendFailure {
        if(!enabled) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.PERMANENT,"web_push_disabled");
        if(!allowAnyHostForTest&&!allowedEndpoint(endpoint)) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,"web_push_endpoint_refused");
        final byte[] body;
        final URI uri;
        try {
            uri=URI.create(endpoint);
            // Same words as the phone notice; no dish, video or result data leaves the server.
            var words=AnalysisNotifications.words(kind,requestId);
            byte[] payload=JSON.writeValueAsBytes(Map.of("title",words.title(),"body",words.body(),
                "request_id",requestId,"url",words.url()));
            body=encrypt(payload,B64D.decode(p256dh),B64D.decode(auth),null,null);
        } catch(Exception e) { throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.PERMANENT,"web_push_payload_invalid"); }
        var request=HttpRequest.newBuilder(uri).timeout(timeout)
            .header("Content-Type","application/octet-stream").header("Content-Encoding","aes128gcm")
            .header("TTL","86400").header("Urgency","normal")
            // A resend of the same result replaces an undelivered copy at the push service instead of adding one.
            .header("Topic",topic(requestId))
            .header("Authorization","vapid t="+vapidJwt(uri)+", k="+publicKey)
            .POST(HttpRequest.BodyPublishers.ofByteArray(body)).build();
        final int status;
        try { status=http.send(request,HttpResponse.BodyHandlers.discarding()).statusCode(); }
        catch(InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.AMBIGUOUS,"transport_interrupted");
        } catch(IOException e) { throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.AMBIGUOUS,"transport_unknown"); }
        if(status==201||status==200||status==202) return;
        // 404/410: the person turned notifications off or removed the web app; the subscription is gone for good.
        if(status==404||status==410) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.DEVICE_NOT_REGISTERED,"http_"+status);
        if(status==408) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.AMBIGUOUS,"http_408");
        if(status==429||status>=500) throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.RETRYABLE,"http_"+status);
        throw new ExpoPushProvider.SendFailure(ExpoPushProvider.FailureKind.PERMANENT,"http_"+status);
    }

    static String topic(String requestId) {
        try { return B64.encodeToString(Arrays.copyOf(MessageDigest.getInstance("SHA-256").digest(requestId.getBytes(StandardCharsets.UTF_8)),24)); }
        catch(NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    /** RFC 8292: ES256 token for the push service's origin, valid 12 hours (the limit is 24). */
    String vapidJwt(URI endpoint) {
        try {
            String aud=endpoint.getScheme()+"://"+endpoint.getHost()+(endpoint.getPort()==-1?"":":"+endpoint.getPort());
            String header=B64.encodeToString("{\"typ\":\"JWT\",\"alg\":\"ES256\"}".getBytes(StandardCharsets.UTF_8));
            String claims=B64.encodeToString(JSON.writeValueAsBytes(Map.of("aud",aud,"exp",System.currentTimeMillis()/1000+12*3600,"sub",subject)));
            var signer=Signature.getInstance("SHA256withECDSAinP1363Format");
            signer.initSign(privateKey);
            signer.update((header+"."+claims).getBytes(StandardCharsets.US_ASCII));
            return header+"."+claims+"."+B64.encodeToString(signer.sign());
        } catch(Exception e) { throw new IllegalStateException("vapid_sign_failed"); }
    }

    /**
     * RFC 8291 section 3-4: one aes128gcm record. salt and the sender's one-time key pair are random;
     * tests may fix them to compare with the RFC's worked example.
     */
    static byte[] encrypt(byte[] plaintext,byte[] uaPublic,byte[] authSecret,byte[] fixedSalt,KeyPair fixedSender) throws GeneralSecurityException {
        if(plaintext.length>RECORD_SIZE-17) throw new GeneralSecurityException("payload_too_large");
        KeyPair sender=fixedSender;
        if(sender==null) { var g=KeyPairGenerator.getInstance("EC");g.initialize(new ECGenParameterSpec("secp256r1"));sender=g.generateKeyPair(); }
        byte[] salt=fixedSalt;
        if(salt==null) { salt=new byte[16];new SecureRandom().nextBytes(salt); }
        byte[] asPublic=rawPublic((ECPublicKey)sender.getPublic());
        var agreement=KeyAgreement.getInstance("ECDH");
        agreement.init(sender.getPrivate());
        agreement.doPhase(publicFromRaw(uaPublic),true);
        byte[] ecdhSecret=agreement.generateSecret();
        byte[] prkKey=hmac(authSecret,ecdhSecret);
        byte[] keyInfo=concat("WebPush: info\0".getBytes(StandardCharsets.US_ASCII),uaPublic,asPublic,new byte[]{1});
        byte[] ikm=hmac(prkKey,keyInfo);
        byte[] prk=hmac(salt,ikm);
        byte[] cek=Arrays.copyOf(hmac(prk,"Content-Encoding: aes128gcm\0\1".getBytes(StandardCharsets.US_ASCII)),16);
        byte[] nonce=Arrays.copyOf(hmac(prk,"Content-Encoding: nonce\0\1".getBytes(StandardCharsets.US_ASCII)),12);
        var cipher=Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE,new SecretKeySpec(cek,"AES"),new GCMParameterSpec(128,nonce));
        byte[] sealed=cipher.doFinal(concat(plaintext,new byte[]{2})); // 0x02: last (and only) record, no padding
        byte[] header=ByteBuffer.allocate(16+4+1+65).put(salt).putInt(RECORD_SIZE).put((byte)65).put(asPublic).array();
        return concat(header,sealed);
    }

    static PublicKey publicFromRaw(byte[] raw) throws GeneralSecurityException {
        if(raw.length!=65||raw[0]!=4) throw new InvalidKeyException("point_invalid");
        var point=new ECPoint(new BigInteger(1,Arrays.copyOfRange(raw,1,33)),new BigInteger(1,Arrays.copyOfRange(raw,33,65)));
        // KeyFactory does not check this: y^2 = x^3 + ax + b (mod p), so a forged point is refused before ECDH.
        BigInteger p=((ECFieldFp)P256.getCurve().getField()).getP(), x=point.getAffineX(), y=point.getAffineY();
        if(x.compareTo(p)>=0||y.compareTo(p)>=0
            ||!y.modPow(BigInteger.TWO,p).equals(x.pow(3).add(P256.getCurve().getA().multiply(x)).add(P256.getCurve().getB()).mod(p)))
            throw new InvalidKeyException("point_not_on_curve");
        return KeyFactory.getInstance("EC").generatePublic(new ECPublicKeySpec(point,P256));
    }
    static byte[] rawPublic(ECPublicKey key) {
        return concat(new byte[]{4},fixed32(key.getW().getAffineX()),fixed32(key.getW().getAffineY()));
    }
    private static byte[] fixed32(BigInteger v) {
        byte[] b=v.toByteArray();
        if(b.length==32) return b;
        if(b.length>32) return Arrays.copyOfRange(b,b.length-32,b.length);
        byte[] out=new byte[32];System.arraycopy(b,0,out,32-b.length,b.length);return out;
    }
    private static byte[] hmac(byte[] key,byte[] data) throws GeneralSecurityException {
        var mac=Mac.getInstance("HmacSHA256");mac.init(new SecretKeySpec(key,"HmacSHA256"));return mac.doFinal(data);
    }
    private static byte[] concat(byte[]... parts) {
        var out=new ByteArrayOutputStream();
        for(byte[] p:parts) out.writeBytes(p);
        return out.toByteArray();
    }
}
