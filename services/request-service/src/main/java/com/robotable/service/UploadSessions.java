package com.robotable.service;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.security.MessageDigest;
import java.sql.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.Semaphore;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;

/**
 * S15P31E109-280: numbered-part resumable upload. A client declares the whole file (size, sha256), sends fixed-size parts
 * by index in any order, can ask which parts arrived after a broken connection, and finalizes into the same
 * {@code media:<uuid>} reference used by POST /api/v1/requests. Parts stay separate files; ffprobe and the worker read
 * them in manifest order, so a 400MiB video never needs a merged copy (2x disk).
 */
@Service @DependsOn("serviceMigrations")
public class UploadSessions {
    static final int MAX_CHUNK_BYTES=16777216;
    // -556 phone QA: a 5-minute phone video is 530-660MB (1080p, often HEVC); 400MiB refused every real recording
    static final long MAX_TOTAL_BYTES=4294967296L;
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private final MediaInputs inputs;
    private final Path root;
    private final int chunkBytes,sessionLifetime,finalizedLifetime,maxDuration;
    private final long ownerBytes,globalBytes,diskReserve;
    // Part writes are disk-bound; finalize hashes up to 400MiB and runs ffprobe. Both stay small like the existing inputs semaphore.
    private final Semaphore partWrites=new Semaphore(2),finalizing=new Semaphore(1);
    record Session(UUID id,String owner,String sha,long bytes,int chunk,int count,String state,Instant expires,boolean expired,UUID input,boolean purged) {}
    record Part(int index,long offset,int bytes,String sha) {}
    record Stored(Map<String,Object> body,boolean created) {}

    UploadSessions(DataSource ds,PlatformTransactionManager manager,MediaInputs inputs,@Value("${service.artifact-root}") String artifactRoot,
                   @Value("${service.resumable.chunk-bytes:16777216}") int chunkBytes,
                   @Value("${service.resumable.session-lifetime-seconds:86400}") int sessionLifetime,
                   @Value("${service.finalized-lifetime-seconds}") int finalizedLifetime,
                   @Value("${service.resumable.max-duration-seconds:3600}") int maxDuration,
                   @Value("${service.resumable.owner-retained-bytes:10737418240}") long ownerBytes,
                   @Value("${service.resumable.global-retained-bytes:214748364800}") long globalBytes,
                   @Value("${service.resumable.disk-reserve-bytes:21474836480}") long diskReserve) throws IOException {
        if(chunkBytes<1||chunkBytes>MAX_CHUNK_BYTES)throw new IllegalArgumentException("service.resumable.chunk-bytes must be 1.."+MAX_CHUNK_BYTES);
        db=new JdbcTemplate(ds);tx=new TransactionTemplate(manager);this.inputs=inputs;
        root=MediaInputs.uploadRoot(artifactRoot);Files.createDirectories(root);
        this.chunkBytes=chunkBytes;this.sessionLifetime=sessionLifetime;this.finalizedLifetime=finalizedLifetime;this.maxDuration=maxDuration;
        this.ownerBytes=ownerBytes;this.globalBytes=globalBytes;this.diskReserve=diskReserve;
    }

    Map<String,Object> limits() {
        var m=new LinkedHashMap<String,Object>();
        m.put("chunk_max_bytes",MAX_CHUNK_BYTES);m.put("chunk_bytes",chunkBytes);m.put("max_total_bytes",MAX_TOTAL_BYTES);
        m.put("max_duration_s",maxDuration);m.put("max_width_px",3840);m.put("max_height_px",3840);m.put("max_frame_rate",120);
        m.put("accepted_media_types",List.of("video/mp4","video/quicktime","video/3gpp","video/x-m4v"));m.put("video_codecs",List.of("h264","hevc","mpeg4"));
        m.put("part_content_type","application/octet-stream");m.put("part_sha256_header","X-Part-Sha256");
        m.put("session_lifetime_s",sessionLifetime);m.put("finalized_lifetime_s",finalizedLifetime);
        m.put("owner_retained_bytes",ownerBytes);m.put("global_retained_bytes",globalBytes);m.put("merged_copy",false);return m;
    }

    private static Session session(ResultSet r,int n) throws SQLException {
        return new Session(r.getObject("id",UUID.class),r.getString("owner_id"),r.getString("sha256"),r.getLong("size_bytes"),r.getInt("chunk_bytes"),
            r.getInt("part_count"),r.getString("state"),r.getTimestamp("expires_at").toInstant(),r.getBoolean("expired"),r.getObject("input_id",UUID.class),
            r.getTimestamp("purged_at")!=null);
    }
    private Session owned(String actor,UUID id,boolean lock) {
        var rows=db.query("SELECT *,expires_at<=clock_timestamp() AS expired FROM robotable_service.upload_session WHERE id=?"+(lock?" FOR UPDATE":""),UploadSessions::session,id);
        if(rows.isEmpty()||!rows.get(0).owner.equals(actor))throw new Problem(404,"not_found");return rows.get(0);
    }
    private List<Part> parts(UUID id) {
        return db.query("SELECT part_index,offset_bytes,size_bytes,sha256 FROM robotable_service.upload_part WHERE upload_id=? ORDER BY part_index",
            (r,n)->new Part(r.getInt(1),r.getLong(2),r.getInt(3),r.getString(4)),id);
    }
    private int expectedSize(Session s,int index) {return index<s.count-1?s.chunk:(int)(s.bytes-(long)s.chunk*(s.count-1));}
    private static Map<String,Object> part(Part p) {
        var m=new LinkedHashMap<String,Object>();m.put("index",p.index);m.put("offset",p.offset);m.put("size_bytes",p.bytes);m.put("sha256",p.sha);return m;
    }
    private Map<String,Object> descriptor(Session s) {
        var received=parts(s.id);
        var m=new LinkedHashMap<String,Object>();m.put("upload_id",s.id);
        m.put("state",s.purged?"purged":s.state.equals("receiving")&&s.expired?"expired":s.state);m.put("size_bytes",s.bytes);m.put("sha256",s.sha);
        m.put("chunk_bytes",s.chunk);m.put("part_count",s.count);m.put("received_parts",received.size());m.put("expires_at",s.expires);
        m.put("parts",received.stream().map(UploadSessions::part).toList());
        Map<String,Object> input=s.input==null?null:inputs.descriptor(inputs.get(s.input,false));
        m.put("input_ref",input==null?null:input.get("input_ref"));m.put("input",input);return m;
    }

    public Map<String,Object> create(String actor,Long size,String sha) {
        if(size==null||size<=0||sha==null||!sha.matches("[a-f0-9]{64}"))throw new Problem(400,"invalid_input");
        if(size>MAX_TOTAL_BYTES)throw new Problem(413,"media_too_large");
        int count=(int)((size+chunkBytes-1)/chunkBytes);
        return tx.execute(t -> {
            db.queryForObject("SELECT pg_advisory_xact_lock(280)",Object.class);
            // Every declared session counts, also unfinished or expired ones. Only a purged upload (S15P31E109-562: its files were deleted
            // after delivery or a consent withdrawal) frees its share again.
            long owner=db.queryForObject("SELECT COALESCE(sum(size_bytes),0) FROM robotable_service.upload_session WHERE owner_id=? AND purged_at IS NULL",Long.class,actor);
            long all=db.queryForObject("SELECT COALESCE(sum(size_bytes),0) FROM robotable_service.upload_session WHERE purged_at IS NULL",Long.class);
            if(owner+size>ownerBytes||all+size>globalBytes)throw new Problem(413,"media_retained_quota");
            try {if(Files.getFileStore(root).getUsableSpace()<size+diskReserve)throw new Problem(507,"input_storage_full");}
            catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
            UUID id=UUID.randomUUID();
            try {Files.createDirectory(root.resolve(id.toString()));}catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
            db.update("INSERT INTO robotable_service.upload_session(id,owner_id,sha256,size_bytes,chunk_bytes,part_count,state,expires_at) VALUES (?,?,?,?,?,?,'receiving',clock_timestamp()+(? * interval '1 second'))",
                id,actor,sha,size,chunkBytes,count,sessionLifetime);
            return descriptor(owned(actor,id,false));
        });
    }

    public Map<String,Object> status(String actor,UUID id) {return descriptor(owned(actor,id,false));}

    /** Stores one numbered part. Same index + same bytes is an idempotent replay (created=false); different bytes are refused. */
    public Stored putPart(String actor,UUID id,int index,String sha,String contentType,InputStream body) {
        if(sha==null||!sha.matches("[a-f0-9]{64}"))throw new Problem(400,"invalid_part_sha256");
        if(contentType==null||!contentType.toLowerCase(Locale.ROOT).startsWith("application/octet-stream"))throw new Problem(415,"unsupported_media_type");
        Session s=owned(actor,id,false);
        if(s.purged)throw new Problem(410,"upload_purged");
        if(s.expired&&s.state.equals("receiving"))throw new Problem(410,"upload_expired");
        if(s.state.equals("finalized"))throw new Problem(409,"upload_finalized");
        if(index<0||index>=s.count)throw new Problem(400,"invalid_part_index");
        int expected=expectedSize(s,index);
        Optional<Part> prior=parts(id).stream().filter(p->p.index==index).findFirst();
        if(prior.isPresent())return replay(s,prior.get(),sha);
        if(!partWrites.tryAcquire())throw new Problem(429,"media_capacity_busy");
        Path dir=root.resolve(id.toString()),temp=dir.resolve(index+".part."+UUID.randomUUID()+".tmp"),target=dir.resolve(index+".part");
        try {
            String actual;
            try(FileChannel out=FileChannel.open(temp,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)) {
                MessageDigest digest=MessageDigest.getInstance("SHA-256");byte[] block=new byte[65536];long count=0;int n;
                while((n=body.read(block))!=-1) {
                    count+=n;if(count>expected)throw new Problem(413,"part_too_large");
                    digest.update(block,0,n);var buffer=ByteBuffer.wrap(block,0,n);while(buffer.hasRemaining())out.write(buffer);
                }
                out.force(true);
                if(count!=expected)throw new Problem(422,"part_size_mismatch");
                actual=HexFormat.of().formatHex(digest.digest());
            }
            if(!actual.equals(sha))throw new Problem(422,"part_sha256_mismatch");
            return tx.execute(t -> {
                Session locked=owned(actor,id,true);
                if(locked.purged)throw new Problem(410,"upload_purged");
                if(locked.state.equals("finalized"))throw new Problem(409,"upload_finalized");
                if(locked.expired)throw new Problem(410,"upload_expired");
                var raced=parts(id).stream().filter(p->p.index==index).findFirst();
                if(raced.isPresent())return replay(locked,raced.get(),sha);
                long offset=(long)locked.chunk*index;
                db.update("INSERT INTO robotable_service.upload_part(upload_id,part_index,offset_bytes,size_bytes,sha256) VALUES (?,?,?,?,?)",id,index,offset,expected,sha);
                // A file left by an earlier rolled-back commit has no row; it is replaced by these verified bytes.
                try {Files.move(temp,target,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);}
                catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
                var m=part(new Part(index,offset,expected,sha));m.put("upload_id",id);m.put("received_parts",parts(id).size());m.put("part_count",locked.count);
                return new Stored(m,true);
            });
        } catch(Problem e){throw e;}
        catch(Exception e){throw new Problem(503,"input_storage_unavailable");}
        finally {
            // Only the unaccepted temporary copy is removed; accepted part files are never deleted by this service.
            try {Files.deleteIfExists(temp);}catch(IOException ignored){}
            partWrites.release();
        }
    }
    private Stored replay(Session s,Part p,String sha) {
        if(!p.sha.equals(sha))throw new Problem(409,"part_conflict");
        var m=part(p);m.put("upload_id",s.id);m.put("received_parts",parts(s.id).size());m.put("part_count",s.count);return new Stored(m,false);
    }

    /** Verifies every part and the whole-file hash, probes the parts in manifest order and registers media:<upload_id>. */
    public Map<String,Object> finalizeUpload(String actor,UUID id) {
        if(!finalizing.tryAcquire())throw new Problem(429,"media_capacity_busy");
        try {return tx.execute(t -> {
            Session s=owned(actor,id,true);
            if(s.purged)throw new Problem(410,"upload_purged");
            if(s.state.equals("finalized"))return descriptor(s);
            if(s.expired)throw new Problem(410,"upload_expired");
            var received=parts(id);
            if(received.size()!=s.count)throw new Problem(409,"upload_incomplete");
            long started=System.nanoTime();
            List<Path> files=new ArrayList<>();for(Part p:received)files.add(root.resolve(id.toString()).resolve(p.index+".part"));
            MediaInputs.verifyParts(files,received.stream().map(p->(long)p.bytes).toList(),received.stream().map(Part::sha).toList(),s.sha,s.bytes);
            MediaInputs.checkContainer(files.get(0));
            long probeStart=System.nanoTime();
            JsonNode raw=inputs.probeConcat(root.resolve(id.toString()),received.size());
            double probeWall=(System.nanoTime()-probeStart)/1e9;
            var media=MediaInputs.summarize(raw,maxDuration,true);
            db.update("INSERT INTO robotable_service.media_input(id,owner_id,sha256,size_bytes,state,storage_kind,finalized_at,expires_at,media_json,probe_wall_s,finalize_wall_s) "+
                "VALUES (?,?,?,?,'finalized','parts',clock_timestamp(),clock_timestamp()+(? * interval '1 second'),?,?,?)",
                id,actor,s.sha,s.bytes,finalizedLifetime,MediaInputs.JSON.writeValueAsString(media),probeWall,(System.nanoTime()-started)/1e9);
            db.update("UPDATE robotable_service.upload_session SET state='finalized',finalized_at=clock_timestamp(),input_id=? WHERE id=?",id,id);
            return descriptor(owned(actor,id,false));
        });} finally {finalizing.release();}
    }

    // ---- S15P31E109-562: delivery of consented videos to the app service (DeliveryApi, shared-key loopback API) ----
    // The app service decides who may keep a video (consent, 30 days after delivery); this service only reports, streams and deletes.

    private Session any(UUID id,boolean lock) {
        var rows=db.query("SELECT *,expires_at<=clock_timestamp() AS expired FROM robotable_service.upload_session WHERE id=?"+(lock?" FOR UPDATE":""),UploadSessions::session,id);
        if(rows.isEmpty())throw new Problem(404,"not_found");return rows.get(0);
    }

    /** Owner, declared size/hash and state of one upload. Never a path. state: receiving | finalized | purged. */
    public Map<String,Object> deliveryStatus(UUID id) {
        Session s=any(id,false);
        var m=new LinkedHashMap<String,Object>();
        m.put("upload_id",s.id);m.put("owner_id",s.owner);m.put("state",s.purged?"purged":s.state);m.put("size_bytes",s.bytes);m.put("sha256",s.sha);
        m.put("part_count",s.count);m.put("received_parts",parts(id).size());m.put("expires_at",s.expires);return m;
    }

    /**
     * The exact bytes of a finalized upload, parts streamed in manifest order. The finalized-input lifetime (30 minutes) only limits
     * creating new requests, so it is not checked here; a purged or unfinished upload is refused. The caller re-hashes what it receives.
     */
    MediaInputs.Source deliveryContent(UUID id) {
        Session s=any(id,false);
        if(s.purged)throw new Problem(410,"upload_purged");
        if(!s.state.equals("finalized"))throw new Problem(409,"upload_not_finalized");
        var received=parts(id);
        if(received.size()!=s.count)throw new Problem(409,"input_integrity_error");
        var streams=new ArrayList<InputStream>();
        try {
            for(Part p:received)streams.add(new BufferedInputStream(Files.newInputStream(root.resolve(id.toString()).resolve(p.index+".part")),65536));
        } catch(IOException e) {
            for(InputStream opened:streams)try{opened.close();}catch(IOException ignored){}
            throw new Problem(409,"input_integrity_error");
        }
        return new MediaInputs.Source(s.bytes,new SequenceInputStream(Collections.enumeration(streams)));
    }

    /**
     * Deletes the files of one upload (finished or not) and marks it purged. Safe to repeat: a second call answers already=true.
     * Rows stay (owner, size, sha256) as the record of what existed; the files go first, so a crash in between leaves a row that
     * still says "kept" and the next call finishes the job.
     */
    public Map<String,Object> purge(UUID id) {
        return tx.execute(t -> {
            Session s=any(id,true);
            var m=new LinkedHashMap<String,Object>();m.put("upload_id",id);
            if(s.purged){m.put("purged",true);m.put("already",true);return m;}
            long removed=deleteFiles(id);
            db.update("UPDATE robotable_service.upload_session SET purged_at=clock_timestamp() WHERE id=?",id);
            db.update("UPDATE robotable_service.media_input SET purged_at=clock_timestamp() WHERE id=? AND purged_at IS NULL",id);
            m.put("purged",true);m.put("already",false);m.put("bytes_removed",removed);return m;
        });
    }

    /**
     * S15P31E109-869: the owner gives up an unfinished upload (the app's "그만두기", or a new video sent instead of a stopped one).
     * Only a session still receiving parts (expired or not) is emptied: a finalized upload may already be a request's input, so it is
     * refused (409) and left to the delivery/retention rules. A purged one answers already=true, so the app can repeat the call.
     * The parts go at once, so they stop counting against the owner's retained quota (create() counts every unpurged session).
     */
    public Map<String,Object> abandon(String actor,UUID id) {
        return tx.execute(t -> {
            Session s=owned(actor,id,true);
            var m=new LinkedHashMap<String,Object>();m.put("upload_id",id);
            if(s.purged){m.put("purged",true);m.put("already",true);return m;}
            if(s.state.equals("finalized"))throw new Problem(409,"upload_finalized");
            long removed=deleteFiles(id);
            db.update("UPDATE robotable_service.upload_session SET purged_at=clock_timestamp() WHERE id=?",id);
            m.put("purged",true);m.put("already",false);m.put("bytes_removed",removed);return m;
        });
    }

    /** Regular files directly inside the upload's own folder only (numbered parts and leftover temporary parts); links are never followed. */
    private long deleteFiles(UUID id) {
        Path dir=root.resolve(id.toString());
        if(!Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS))return 0;
        long removed=0;
        try(var listed=Files.list(dir)) {
            for(Path f:listed.toList()) {
                if(!Files.isRegularFile(f,LinkOption.NOFOLLOW_LINKS))continue;
                long size=Files.size(f);Files.delete(f);removed+=size;
            }
            Files.deleteIfExists(dir);
        } catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
        return removed;
    }
}
