package com.robotable.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** 이번 온라인 모집에 연결된 원본만 별도 연구 폴더에 검증해 보관한다. */
@Component
class ParticipationMediaArchive {
    private static final Logger log = LoggerFactory.getLogger(ParticipationMediaArchive.class);
    private final JdbcTemplate db;
    private final VideoStore store;
    private final TransactionTemplate tx;
    private final Path root;

    ParticipationMediaArchive(JdbcTemplate db, VideoStore store, PlatformTransactionManager txm,
        @Value("${app.participation.media-root:/srv/robotable-app/research-media}") String mediaRoot) {
        this.db=db; this.store=store; this.tx=new TransactionTemplate(txm);
        this.root=Path.of(mediaRoot).toAbsolutePath().normalize();
    }

    private record Pending(UUID upload, long size, String sha) {}

    @Scheduled(initialDelayString="${app.participation.media-initial-delay-ms:30000}",
        fixedDelayString="${app.participation.media-retry-ms:300000}")
    void scheduled() { sweepQuietly(); }

    int sweepQuietly() {
        if (!store.configured()) return 0;
        try { return sweep(); }
        catch (RuntimeException e) { log.warn("participation media archive sweep failed: {}",e.toString()); return 0; }
    }

    int sweep() {
        List<UUID> ids=db.queryForList("SELECT upload_id FROM app_service.participation_media_archive WHERE state='pending' ORDER BY requested_at LIMIT 100",UUID.class);
        int done=0;
        for (UUID id:ids) {
            try {
                if (Boolean.TRUE.equals(tx.execute(t -> archiveOne(id)))) done++;
            } catch (RuntimeException e) {
                log.warn("participation media {} will be retried: {}",id,e.toString());
            }
        }
        return done;
    }

    private boolean archiveOne(UUID id) {
        // 삭제 작업과 같은 잠금. 복사 도중 원본을 지우거나, 검증 전에 삭제를 승인할 수 없다.
        db.queryForObject("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0)) IS NULL",Boolean.class,id.toString());
        List<Pending> rows=db.query("SELECT upload_id,size_bytes,sha256 FROM app_service.participation_media_archive WHERE upload_id=? AND state='pending' FOR UPDATE",
            (rs,n)->new Pending(rs.getObject(1,UUID.class),rs.getLong(2),rs.getString(3).trim()),id);
        if (rows.isEmpty()) return false;
        Pending p=rows.get(0);
        try {
            copy(p);
            db.update("UPDATE app_service.participation_media_archive SET state='verified',verified_at=clock_timestamp(),attempts=attempts+1,last_error=NULL WHERE upload_id=? AND state='pending'",id);
            log.info("participation media {} verified in research archive",id);
            return true;
        } catch (IOException | VideoStore.Gone | VideoStore.Down e) {
            db.update("UPDATE app_service.participation_media_archive SET attempts=attempts+1,last_error=? WHERE upload_id=? AND state='pending'",
                e.getClass().getSimpleName()+": "+e.getMessage(),id);
            return false;
        }
    }

    private void copy(Pending p) throws IOException {
        if (Files.isSymbolicLink(root)) throw new IOException("archive root is a symbolic link");
        Files.createDirectories(root);
        if (!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)) throw new IOException("archive root unavailable");
        Path finalFile=root.resolve(p.upload()+".mp4");
        if (Files.exists(finalFile,LinkOption.NOFOLLOW_LINKS)) {
            if (valid(finalFile,p)) return; // 이전 실행은 원자 이동 뒤 DB 확정 전에 중단됐을 수 있다.
            throw new IOException("existing archive file differs from registered video");
        }
        VideoStore.Upload source=store.describe(p.upload());
        if (!source.state().equals("finalized")) throw new IOException("source upload is not finalized: "+source.state());
        if (source.size()!=p.size() || !source.sha256().equals(p.sha())) throw new IOException("source metadata differs from registered video");
        Path part=root.resolve(p.upload()+"."+UUID.randomUUID()+".part");
        try {
            String downloaded=store.download(p.upload(),part,p.size());
            if (!downloaded.equals(p.sha())) throw new IOException("download hash differs from registered video");
            try (FileChannel channel=FileChannel.open(part,StandardOpenOption.WRITE)) { channel.force(true); }
            Files.move(part,finalFile,StandardCopyOption.ATOMIC_MOVE);
            if (!valid(finalFile,p)) throw new IOException("archive verification failed after move");
        } finally { Files.deleteIfExists(part); }
    }

    private static boolean valid(Path file,Pending p) throws IOException {
        if (!Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS) || Files.size(file)!=p.size()) return false;
        MessageDigest digest=VideoStore.sha256();
        try (InputStream in=Files.newInputStream(file,LinkOption.NOFOLLOW_LINKS)) {
            byte[] buf=new byte[65536]; int n;
            while ((n=in.read(buf))!=-1) digest.update(buf,0,n);
        }
        return HexFormat.of().formatHex(digest.digest()).equals(p.sha());
    }
}
