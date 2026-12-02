package com.robotable.service;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.sql.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.DependsOn;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Only customer-uploaded local bytes. No original filenames, input URLs or research paths are used. */
@Service @DependsOn("serviceMigrations")
public class MediaInputs {
    static final long MAX_BYTES=33554432, OWNER_BYTES=67108864, GLOBAL_BYTES=268435456;
    static final JsonMapper JSON=JsonMapper.builder().build();
    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private final Path root,uploads;
    private final String ffprobe;
    private final int timeout,uploadLifetime,finalizedLifetime;
    private final Semaphore work=new Semaphore(1);
    record Input(UUID id,String owner,String sha,long bytes,String state,Instant expires,boolean expired,
                 String media,Double probeWall,Double finalizeWall,String storage,boolean purged) {}
    /** Exact retained bytes for the worker: one file, or numbered parts streamed in manifest order (S15P31E109-280). */
    record Source(long size,InputStream stream) {}
    MediaInputs(DataSource ds,PlatformTransactionManager manager,@Value("${service.artifact-root}") String artifactRoot,
                @Value("${service.ffprobe}") String ffprobe,@Value("${service.probe-timeout-seconds}") int timeout,
                @Value("${service.upload-lifetime-seconds}") int uploadLifetime,@Value("${service.finalized-lifetime-seconds}") int finalizedLifetime) throws IOException {
        db=new JdbcTemplate(ds);tx=new TransactionTemplate(manager);root=Path.of(artifactRoot).toAbsolutePath().normalize().resolve("inputs");
        uploads=uploadRoot(artifactRoot);Files.createDirectories(root);this.ffprobe=ffprobe;this.timeout=timeout;this.uploadLifetime=uploadLifetime;this.finalizedLifetime=finalizedLifetime;
    }
    static Input input(ResultSet r,int index) throws SQLException {
        return new Input(r.getObject("id",UUID.class),r.getString("owner_id"),r.getString("sha256"),r.getLong("size_bytes"),r.getString("state"),
            r.getTimestamp("expires_at").toInstant(),r.getBoolean("expired"),r.getString("media_json"),
            (Double)r.getObject("probe_wall_s"),(Double)r.getObject("finalize_wall_s"),r.getString("storage_kind"),r.getTimestamp("purged_at")!=null);
    }
    Input get(UUID id,boolean lock) {
        var rows=db.query("SELECT *,expires_at<=clock_timestamp() AS expired FROM robotable_service.media_input WHERE id=?"+(lock?" FOR UPDATE":""),MediaInputs::input,id);
        if(rows.isEmpty())throw new Problem(404,"not_found");return rows.get(0);
    }
    private Input owned(String actor,UUID id,boolean lock) {Input i=get(id,lock);if(!i.owner.equals(actor))throw new Problem(404,"not_found");return i;}
    // S15P31E109-562: a purged input (its files were deleted after delivery or a consent withdrawal) can never be used again.
    private static void alive(Input i) {if(i.purged)throw new Problem(410,"input_purged");if(i.expired)throw new Problem(410,"input_expired");}
    Input usable(UUID id) {Input i=get(id,false);alive(i);if(!i.state.equals("finalized"))throw new Problem(409,"input_not_finalized");return i;}
    Input resolve(String actor,String ref) {
        UUID id;
        try {if(!ref.startsWith("media:"))throw new IllegalArgumentException();id=UUID.fromString(ref.substring(6));}
        catch(IllegalArgumentException e){throw new Problem(400,"unsupported_input_ref");}
        Input i=owned(actor,id,false);alive(i);if(!i.state.equals("finalized"))throw new Problem(409,"input_not_finalized");return i;
    }
    static Map<String,Object> limits() {
        var m=new LinkedHashMap<String,Object>();m.put("max_bytes",MAX_BYTES);m.put("max_duration_s",60);m.put("max_width_px",1280);m.put("max_height_px",720);
        m.put("max_frame_rate",60);m.put("accepted_media_types",List.of("video/mp4"));m.put("video_codecs",List.of("h264","mpeg4"));
        m.put("upload_lifetime_s",600);m.put("finalized_lifetime_s",1800);m.put("owner_retained_bytes",OWNER_BYTES);m.put("global_retained_bytes",GLOBAL_BYTES);
        m.put("max_concurrent_upload_probe",1);m.put("probe_timeout_s",10);m.put("max_retained_inputs",64);m.put("external_urls",false);return m;
    }
    static Map<String,Object> workerLimits() {return Map.of("max_wall_s",30,"max_decode_frames",120,"max_decode_span_s",5,"threads",1,"max_stdout_bytes",2097152,"artifact_max_bytes",1048576);}
    Map<String,Object> descriptor(Input i) {
        var m=new LinkedHashMap<String,Object>();m.put("upload_id",i.id);m.put("state",i.purged?"purged":i.expired?"expired":i.state);m.put("sha256",i.sha);m.put("size_bytes",i.bytes);m.put("expires_at",i.expires);
        m.put("input_ref",i.state.equals("finalized")&&!i.expired&&!i.purged?"media:"+i.id:null);m.put("media",i.media==null?null:JSON.readTree(i.media));
        m.put("probe_wall_s",i.probeWall);m.put("finalize_wall_s",i.finalizeWall);return m;
    }
    public Map<String,Object> status(String actor,UUID id) {return descriptor(owned(actor,id,false));}
    public Map<String,Object> upload(String actor,MultipartFile part) {
        if(part.isEmpty())throw new Problem(422,"empty_media");
        if(part.getSize()>MAX_BYTES)throw new Problem(413,"media_too_large");
        if(!"video/mp4".equals(part.getContentType()))throw new Problem(415,"unsupported_media_type");
        if(!work.tryAcquire())throw new Problem(429,"media_capacity_busy");
        try {return tx.execute(t -> {
            db.queryForObject("SELECT pg_advisory_xact_lock(210)",Object.class);
            // Part uploads (storage_kind='parts') have their own retained quota in UploadSessions and stay out of this 64MiB/256MiB budget.
            long owner=db.queryForObject("SELECT COALESCE(sum(size_bytes),0) FROM robotable_service.media_input WHERE owner_id=? AND storage_kind='file' AND purged_at IS NULL",Long.class,actor);
            long all=db.queryForObject("SELECT COALESCE(sum(size_bytes),0) FROM robotable_service.media_input WHERE storage_kind='file' AND purged_at IS NULL",Long.class);
            if(owner+part.getSize()>OWNER_BYTES||all+part.getSize()>GLOBAL_BYTES)throw new Problem(413,"media_retained_quota");
            try(var retained=Files.list(root)) {
                var entries=retained.toList();long physical=0;
                for(Path retainedFile:entries)if(Files.isRegularFile(retainedFile,LinkOption.NOFOLLOW_LINKS))physical+=Files.size(retainedFile);
                if(entries.size()>=64||physical+part.getSize()>GLOBAL_BYTES)throw new Problem(413,"media_retained_quota");
            }catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
            UUID id=UUID.randomUUID();Path file=file(id);long count=0;
            try(InputStream in=part.getInputStream();FileChannel out=FileChannel.open(file,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)) {
                byte[] block=new byte[65536];int n;
                while((n=in.read(block))!=-1) {count+=n;if(count>MAX_BYTES)throw new Problem(413,"media_too_large");var buffer=ByteBuffer.wrap(block,0,n);while(buffer.hasRemaining())out.write(buffer);}
                out.force(true);
            } catch(IOException e){throw new Problem(503,"input_storage_unavailable");}
            if(count!=part.getSize())throw new Problem(422,"incomplete_upload");
            String sha=hash(file,count);
            db.update("INSERT INTO robotable_service.media_input(id,owner_id,sha256,size_bytes,state,expires_at) VALUES (?,?,?,?,'uploaded',clock_timestamp()+(? * interval '1 second'))",id,actor,sha,count,uploadLifetime);
            return descriptor(get(id,false));
        });} finally {work.release();}
    }
    public Map<String,Object> finalizeInput(String actor,UUID id,String expected,long bytes) {
        if(expected==null||!expected.matches("[a-f0-9]{64}")||bytes<=0)throw new Problem(400,"invalid_input");
        if(!work.tryAcquire())throw new Problem(429,"media_capacity_busy");
        try {return tx.execute(t -> {
            Input i=owned(actor,id,true);alive(i);
            if(!i.sha.equals(expected)||i.bytes!=bytes)throw new Problem(409,"input_integrity_error");
            if(i.state.equals("finalized"))return descriptor(i);
            long started=System.nanoTime();verify(i);checkContainer(file(id));
            long probeStart=System.nanoTime();JsonNode raw=probe(null,file(id).toString(),"file");double probeWall=(System.nanoTime()-probeStart)/1e9;
            var media=summarize(raw,60,false);
            db.update("UPDATE robotable_service.media_input SET state='finalized',finalized_at=clock_timestamp(),expires_at=clock_timestamp()+(? * interval '1 second'),media_json=?,probe_wall_s=?,finalize_wall_s=? WHERE id=?",finalizedLifetime,JSON.writeValueAsString(media),probeWall,(System.nanoTime()-started)/1e9,id);
            return descriptor(get(id,false));
        });} finally {work.release();}
    }
    static double number(String text) {try{return Double.parseDouble(text);}catch(NumberFormatException e){return Double.NaN;}}
    static Path uploadRoot(String artifactRoot) {return Path.of(artifactRoot).toAbsolutePath().normalize().resolve("uploads");}
    /** MP4 ISO ftyp brand gate shared by single-file and part uploads; it reads only the first 12 bytes. */
    static void checkContainer(Path first) {
        try(var in=Files.newInputStream(first)) {
            byte[] header=in.readNBytes(12);
            if(header.length<12||header[4]!='f'||header[5]!='t'||header[6]!='y'||header[7]!='p')throw new Problem(422,"unsupported_media_content");
            String brand=new String(header,8,4,java.nio.charset.StandardCharsets.US_ASCII);
            // S15P31E109-781: phones also write QuickTime-style ("qt  ") and 3GPP brands; ffprobe below still checks the actual streams
            if(!List.of("isom","iso2","iso3","iso4","iso5","iso6","mp41","mp42","avc1","M4V ","MSNV","qt  ","3gp4","3gp5","3gp6").contains(brand))throw new Problem(422,"unsupported_media_content");
        }catch(IOException e){throw new Problem(409,"input_integrity_error");}
    }
    /** Shared probe limits; only the maximum duration differs (60s single file, configurable for part uploads). */
    static Map<String,Object> summarize(JsonNode raw,int maxDuration) {return summarize(raw,maxDuration,false);}
    /** phoneOriginal (part uploads, -556): phone recordings as they are — h264/hevc, up to 4K on the long side, up to 120fps. */
    static Map<String,Object> summarize(JsonNode raw,int maxDuration,boolean phoneOriginal) {
        var streams=raw.path("streams");if(!streams.isArray())throw new Problem(422,"unsupported_media_content");
        // S15P31E109-781: phone recordings carry timed-metadata tracks (codec_type data, e.g. five "mebx" tracks); only picture and sound count toward the limit
        // S15P31E109-896: an iPhone video shared from Files carries a cover picture (an mjpeg "video" stream marked attached_pic); it is not picture to analyse
        int media=0;for(JsonNode stream:streams){if(coverArt(stream))continue;String t=stream.path("codec_type").asText();if(t.equals("video")||t.equals("audio"))media++;}
        if(media>4||streams.size()>16)throw new Problem(422,"unsupported_media_content");
        JsonNode video=null;int videos=0;
        for(JsonNode stream:streams)if(stream.path("codec_type").asText().equals("video")&&!coverArt(stream)){video=stream;videos++;}
        if(videos!=1||video==null)throw new Problem(422,"video_stream_required");
        String codec=video.path("codec_name").asText();int w=video.path("width").asInt(),h=video.path("height").asInt();
        double duration=number(raw.path("format").path("duration").asText());
        String[] rate=video.path("avg_frame_rate").asText().split("/");
        double fps=rate.length==2?number(rate[0])/number(rate[1]):Double.NaN;
        int maxW=phoneOriginal?3840:1280,maxH=phoneOriginal?3840:720,longSide=Math.max(w,h),shortSide=Math.min(w,h);
        boolean sizeOk=phoneOriginal?(longSide<=3840&&shortSide<=2160):(w<=1280&&h<=720);
        if(!(phoneOriginal?List.of("h264","hevc","mpeg4"):List.of("h264","mpeg4")).contains(codec)||w<=0||h<=0||!sizeOk||w>maxW||h>maxH||!Double.isFinite(duration)||duration<=0||duration>maxDuration||!Double.isFinite(fps)||fps<=0||fps>(phoneOriginal?120:60))
            throw new Problem(422,"media_limit_exceeded");
        return Map.of("container","mp4","video_codec",codec,"width_px",w,"height_px",h,"duration_s",duration,"frame_rate",fps);
    }
    static boolean coverArt(JsonNode stream){return stream.path("disposition").path("attached_pic").asInt(0)==1;}
    /** ffprobe reads 0.part|1.part|... through the concat protocol from the part directory; no merged copy is written. */
    JsonNode probeConcat(Path dir,int parts) {
        var target=new StringBuilder("concat:");for(int i=0;i<parts;i++)target.append(i==0?"":"|").append(i).append(".part");
        return probe(dir,target.toString(),"file,concat");
    }
    private JsonNode probe(Path dir,String input,String protocols) {
        Process process=null;ExecutorService reader=Executors.newSingleThreadExecutor(r->{Thread t=new Thread(r,"bounded-media-probe-output");t.setDaemon(true);return t;});
        try {
            var builder=new ProcessBuilder(ffprobe,"-v","error","-threads","1","-max_alloc","8388608","-probesize","1048576","-analyzeduration","5000000",
                "-protocol_whitelist",protocols,"-format_whitelist","mov","-enable_drefs","0","-use_absolute_path","0","-show_format","-show_streams","-of","json",input)
                .redirectError(ProcessBuilder.Redirect.DISCARD);
            // Relative part names keep Windows drive letters out of the concat URL.
            if(dir!=null)builder.directory(dir.toFile());
            process=builder.start();
            Process p=process;Future<byte[]> output=reader.submit(()->p.getInputStream().readNBytes(65537));
            if(!process.waitFor(timeout,TimeUnit.SECONDS))throw new Problem(422,"media_probe_timeout");
            byte[] bytes=output.get(1,TimeUnit.SECONDS);
            if(process.exitValue()!=0||bytes.length>65536)throw new Problem(422,"invalid_media");
            return JSON.readTree(bytes);
        }catch(Problem e){throw e;}catch(Exception e){throw new Problem(422,"media_probe_failed");}
        finally {if(process!=null&&process.isAlive()){process.descendants().forEach(p->p.destroyForcibly());process.destroyForcibly();}reader.shutdownNow();}
    }
    private Path file(UUID id) {return root.resolve(id+".mp4");}
    private static String hash(Path file,long bytes) {
        try {
            if(!Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS)||Files.size(file)!=bytes)throw new Problem(409,"input_integrity_error");
            var digest=java.security.MessageDigest.getInstance("SHA-256");try(var in=Files.newInputStream(file)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)digest.update(b,0,n);}
            return HexFormat.of().formatHex(digest.digest());
        }catch(Problem e){throw e;}catch(Exception e){throw new Problem(409,"input_integrity_error");}
    }
    private List<Path> partFiles(UUID id,List<Long> sizes,List<String> shas) {
        var files=new ArrayList<Path>();
        db.query("SELECT part_index,size_bytes,sha256 FROM robotable_service.upload_part WHERE upload_id=? ORDER BY part_index",(ResultSet r) -> {
            files.add(uploads.resolve(id.toString()).resolve(r.getInt(1)+".part"));sizes.add(r.getLong(2));shas.add(r.getString(3));},id);
        if(files.isEmpty())throw new Problem(409,"input_integrity_error");return files;
    }
    /** Checks each numbered part and the whole-file hash over the parts in order, without writing a merged file. */
    static void verifyParts(List<Path> files,List<Long> sizes,List<String> shas,String sha,long bytes) {
        try {
            var whole=java.security.MessageDigest.getInstance("SHA-256");long total=0;
            for(int k=0;k<files.size();k++) {
                Path f=files.get(k);
                if(!Files.isRegularFile(f,LinkOption.NOFOLLOW_LINKS)||Files.size(f)!=sizes.get(k))throw new Problem(409,"input_integrity_error");
                var part=java.security.MessageDigest.getInstance("SHA-256");
                try(var in=Files.newInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1){part.update(b,0,n);whole.update(b,0,n);total+=n;}}
                if(!HexFormat.of().formatHex(part.digest()).equals(shas.get(k)))throw new Problem(409,"input_integrity_error");
            }
            if(total!=bytes||!HexFormat.of().formatHex(whole.digest()).equals(sha))throw new Problem(409,"input_integrity_error");
        }catch(Problem e){throw e;}catch(Exception e){throw new Problem(409,"input_integrity_error");}
    }
    void verify(Input i) {
        if("parts".equals(i.storage)){var sizes=new ArrayList<Long>();var shas=new ArrayList<String>();verifyParts(partFiles(i.id,sizes,shas),sizes,shas,i.sha,i.bytes);return;}
        if(!hash(file(i.id),i.bytes).equals(i.sha))throw new Problem(409,"input_integrity_error");
    }
    /** Verified source stream for the worker. Part inputs (up to 400MiB) are never loaded into memory as one array. */
    Source open(UUID id) {
        Input i=usable(id);verify(i);
        try {
            if(!"parts".equals(i.storage))return new Source(i.bytes,Files.newInputStream(file(i.id)));
            var files=partFiles(i.id,new ArrayList<>(),new ArrayList<>());
            var streams=new ArrayList<InputStream>();for(Path f:files)streams.add(new BufferedInputStream(Files.newInputStream(f),65536));
            return new Source(i.bytes,new SequenceInputStream(Collections.enumeration(streams)));
        }catch(IOException e){throw new Problem(409,"input_integrity_error");}
    }
}
