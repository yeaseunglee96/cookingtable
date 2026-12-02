package com.robotable.service;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.UUID;
import java.util.*;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicReference;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class ArtifactStore {
    private final Path root;
    private static final org.slf4j.Logger LOG=org.slf4j.LoggerFactory.getLogger(ArtifactStore.class);
    private record Failure(String operation,String code,Instant at) {}
    private final AtomicReference<Failure> lastFailure=new AtomicReference<>();
    ArtifactStore(@Value("${service.artifact-root}") String path) throws IOException {
        if (path.isBlank()) throw new IllegalArgumentException("SERVICE_ARTIFACT_ROOT required");
        root=Path.of(path).toAbsolutePath().normalize();
        Files.createDirectories(root);
        directory("staged",true);
        directory("published",true);
    }
    private Path directory(String state,boolean create) throws IOException {
        // Recovery may recreate only a missing child of the original configured root.
        // Never follow a replaced root/directory alias or recreate a missing root after startup.
        if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)||!root.toRealPath().equals(root))throw new IOException("invalid_root");
        Path dir=root.resolve(state);
        if(create&&!Files.exists(dir,LinkOption.NOFOLLOW_LINKS)){
            try{Files.createDirectory(dir);}catch(FileAlreadyExistsException raced){/* Validate the winner below. */}
        }
        if(!Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS)||!dir.toRealPath().equals(dir))throw new IOException("invalid_directory");
        return dir;
    }
    private void failure(String operation,UUID id,IOException error){
        String code=error instanceof FileAlreadyExistsException?"conflict":error instanceof AccessDeniedException?"access_denied":error instanceof NoSuchFileException?"missing_path":"filesystem_io";
        lastFailure.set(new Failure(operation,code,Instant.now()));
        LOG.warn("artifact_io_failure operation={} artifact_id={} reason={}",operation,id,code);
        // Do not log getMessage()/stack trace: platform IO messages can contain private absolute paths.
    }
    Map<String,Object> status(){
        var result=new LinkedHashMap<String,Object>();var dirs=new LinkedHashMap<String,Object>();boolean ready=true;
        for(String name:List.of("staged","published")){
            boolean present=false,writable=false;
            try{Path dir=directory(name,false);present=true;writable=Files.isWritable(dir);}catch(IOException ignored){}
            dirs.put(name,Map.of("directory_present",present,"os_reports_writable",writable));ready&=present&&writable;
        }
        result.put("status",ready?"ready":"degraded");result.put("probe_scope","metadata-only; no allocation/write test or DB/artifact consistency proof");result.put("directories",dirs);result.put("checked_at",Instant.now());
        Failure old=lastFailure.get();result.put("last_failure",old);return result;
    }
    static String sha(byte[] b) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b)); }
        catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
    private Path file(UUID id, String state) { return root.resolve(state).resolve(id.toString()); }
    void stage(UUID id, byte[] bytes) {
        try {
        Path dir=directory("staged",true);
        try (var channel=FileChannel.open(dir.resolve(id.toString()),StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)) {
            var buffer=ByteBuffer.wrap(bytes);
            while(buffer.hasRemaining()) channel.write(buffer);
            channel.force(true);
        }
        } catch(IOException e) { failure("stage",id,e);throw new Problem(e instanceof FileAlreadyExistsException?409:503,"artifact_storage_unavailable"); }
    }
    void publish(UUID id, String expected, long size) {
        // A prior filesystem move may survive DB rollback. Reverify it on a retry; never infer DB success.
        Path published=file(id,"published"), staged=file(id,"staged");
        Path source=Files.exists(published)?published:staged;
        verify(source,expected,size);
        if(!source.equals(published)) {
            try { directory("published",false);Files.move(staged,published,StandardCopyOption.ATOMIC_MOVE); }
            catch(IOException e) { failure("publish",id,e);throw new Problem(503,"artifact_storage_unavailable"); }
        }
    }
    byte[] read(UUID id,String expected,long size) { return verify(file(id,"published"),expected,size); }
    private byte[] verify(Path path,String expected,long size) {
        try {
            directory(path.getParent().getFileName().toString(),false);
            if(!Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS) || Files.size(path)!=size)
                throw new Problem(409,"artifact_integrity_error");
            byte[] b=Files.readAllBytes(path);
            if(!sha(b).equals(expected)) throw new Problem(409,"artifact_integrity_error");
            return b;
        } catch(IOException e) { failure("read",UUID.fromString(path.getFileName().toString()),e);throw new Problem(409,"artifact_integrity_error"); }
    }
    boolean valid(UUID id,String state,String hash,long size) {
        try { verify(file(id,state),hash,size); return true; } catch(Problem e) { return false; }
    }
    java.util.List<String> names(String state) {
        try(var files=Files.list(directory(state,false))) { return files.map(p->p.getFileName().toString()).toList(); }
        catch(IOException e) { failure("list",null,e);throw new Problem(503,"artifact_storage_unavailable"); }
    }
}
