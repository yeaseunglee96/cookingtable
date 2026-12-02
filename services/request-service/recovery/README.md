# Local service PC transfer ? S15P31E109-209 checkpoint

This is a recovery checkpoint, not a new feature, MR, merge or deployment. Runnable service source is composite **7a7bc71bec43fa878410007411d852414da25734** plus recovery-only files on `checkpoint/S15P31E109-209-local-service-portable-20261027`. Fetch this branch explicitly. It combines 209 -> 210 -> 214 -> 218 -> 221 -> 223, then 226/228/229/233. Keep all ordinary Task branches/MRs separate; this checkpoint does not authorize merging them.

## Durable contents and actual validation

`local-service-20261027.tar.gz` is Git LFS, SHA256 **d56db9c4e807f7a46d65cc962ccf5ba0d42e42b5998a6bd605cf03ce9e28bf8d**, 24,894,392 bytes. It contains ONLY the dedicated local service database, exact V1..V6 migration SQL, Flyway history, sequence states and essential input/published artifact files. No running PG datadir, labels/recipe_pilot database, private worker receipts, credentials/auth logs, raw research folders, model weights or active process memory is included.

Actual isolated restore: **26 tables and 47 files** exactly match exported COPY/file hashes. Native35 request `85732eb3-5149-47e8-853e-7fd177e05e52`, publication rev1/11585 bytes/SHA `3ce1cc6969d4b35a2705094b8312668dee7fcadb3a444aff89f714c29d76524f`, and all six saved-quality comparison rows are preserved. The original bc6 failure row/receipts were never rewritten. See `restore-verification.json` and `database-manifest.json`. Validation DB/artifact directory remain on the old PC; no existing DB was dropped or truncated.

## Restore on another computer

Prerequisites: Git+Git LFS, PostgreSQL **16.13** (or an explicitly reviewed compatible PG16), Python3 with psycopg2, Java **17** supported by the project and Maven wrapper3.9.11. Original runtime used Java17.0.18.8. Build dependencies are not bundled. Do not run `LocalFixture`: it creates a new temporary cluster and database and cannot preserve these IDs.

1. Fetch/checkout the checkpoint and fetch only `services/request-service/recovery/*.tar.gz` with Git LFS. Verify the SHA256 above before restoring. Never treat an LFS pointer as the archive.
2. Start a separate loopback PostgreSQL instance for this local service. Set `PGHOST=127.0.0.1`, `PGPORT`, `PGUSER` and privately inject `PGPASSWORD` if required. No passwords are supplied or archived here.
3. From the recovery directory run:

```powershell
python restore_local_service.py --bundle local-service-20261027.tar.gz --sha256 d56db9c4e807f7a46d65cc962ccf5ba0d42e42b5998a6bd605cf03ce9e28bf8d --new-db robotable_service_restore_newpc --new-artifact-root C:/robotable-local-state/artifacts
```

Both target DB and artifact directory MUST be new; the script refuses existing targets and never drops, truncates or overwrites. On failure, preserve the failed isolated target and choose a distinct new name after inspection. Run against this dedicated service only, never the labeling/research DB. V1..V6 are applied in numeric order to the empty DB; COPY follows nondeferrable FK order with deferred constraints; exact Flyway records and sequence state are restored.

4. Build `services/request-service` using `mvnw.cmd -DskipTests package` (Windows) or `./mvnw -DskipTests package` (POSIX). Prior source checks are recorded in each Task; no new full test run was made just for transfer.
5. Set `SERVICE_DB_URL=jdbc:postgresql://127.0.0.1:<port>/robotable_service_restore_newpc`, `SERVICE_DB_USER`, privately `SERVICE_DB_PASSWORD`, `SERVICE_ARTIFACT_ROOT=C:/robotable-local-state/artifacts`, `SPRING_PROFILES_ACTIVE=local-fixture`. Run the built jar with **`--service.worker-script= --service.worker-password=`** to keep orchestration disabled during recovery. Do not copy a previous machine's private launch command/logs. Fixture authentication is local-only existing source, not production authentication; do not put worker credentials in customer UI.
6. Read health/owner result and OPS projection with your authorized local identity. No new upload, grant, revoke, publication, model or worker job is needed to inspect preserved data. New JVM/instance/query clocks truthfully change. Historical source timestamps/IDs/expiry stay unchanged; do NOT renew grants/TTL to manufacture validity. Expired acquisition does not erase existing published records.

Original live jar SHA: `8eedfea2cbf03d5ae23a479da32f3e5992a27740ba865177909d68e4f4d6092b`. The generated ~87MB jar is not committed; rebuild from pinned source. New builds need not have this byte SHA. Original shared reader stays Task215; Task234 is UNAPPLIED WIP and must not be adopted.

## Worker and reader continuation

The reviewed worker pin is `fcdae8e146156c3ce2577718245881cca91bb35055fe5e5f583018bc94be439a`; media_worker dependency `abd9f19bfa6ed531209ac298f989c0a982957309dff02866ee5d952804fe44a8`. Fetch Task218/MR114 source. Worker stays disabled for handoff. Explicit later operation requires local ffprobe/ffmpeg, unchanged CPU/resource bounds, private credential injection and exact dependency verification. Restoring state is not permission for new processing.

`reader-roots.relative.json` contains portable relative roots, not original absolute Windows paths. `reader-pins.json` records authoritative owner digests/counts. Final reader snapshot: `reader-snapshots-all-20261027.tar.gz`, 695371 bytes, SHA256 `bac2ecde6c102f531cf8f8a3fedae63ec1aa7a0c60d20125da8ffd4b8a29e953`;29 approved roots/239source entries/224unique files, including final model193 owner0760ebfd...30sources. Extract the separately SHA-pinned reader snapshot into a NEW state directory using `extract_reader_snapshots.py`, then run `start_reader.py --reader-checkout <Task215-checkout> --state-root <new-state-root>`. Example from recovery directory (choose a new state directory):

```powershell
python extract_reader_snapshots.py --bundle reader-snapshots-all-20261027.tar.gz --sha256 bac2ecde6c102f531cf8f8a3fedae63ec1aa7a0c60d20125da8ffd4b8a29e953 --new-root C:/robotable-reader-state
python start_reader.py --reader-checkout C:/git/reader-task215 --state-root C:/robotable-reader-state --port 8766
```

Actual portability check extracted224files to a new directory, validated all29roots/239source hashes+ranges, and launched the unchanged Task215 server on temporary8779: manifest200,193/215/233 sample source200, foreignOrigin403. Only that temporary reader was stopped; shared8766 was unchanged.

This passes only explicit local CLI roots to the unchanged reader server; traversal/loopback/CSP/hash/source allowlists remain enforced. No peer manifest is repinned. Browser/source views of other Tasks use frozen file snapshots, not invented clean Git provenance.

## Preserved unfinished state

* `feat/S15P31E109-234-reader-workbench` / `30c736205c7eed84e4f7123e394a9bad4091ac2a`: explicitly **UNAPPLIED**, three UI files plus limitation note, no live adoption or browser QA claim.
* `checkpoint/S15P31E109-209-legacy-local-source-20261027` / `dccb6c6a3cbe86900fc2e24f7c0f8f4d9a16a2b9`: old local209 code/reader changes, historical only, NOT the runnable final source. Excluded validation/private/generated files stay on the old PC.
* `remote-task-heads.json` records exact verified remote heads for the separate owned Task branches. No MR merge/Jira completion is implied.

This archive is consistent local recovery data, not production storage, a performance benchmark or new model quality evidence. Research-priority reset and user budget/ownership limits remain. No EC2/network/CI changes were made; pushes use ci.skip.

## Final shutdown boundary

After all lanes quiesced writes and the recovery archives were durably pushed/fresh-downloaded, all26 original DB COPY hashes and47 essential file hashes were rechecked unchanged, active requests0. Owned service PID4996 was stopped after jar/listener identity checks; dedicated PostgreSQL PID22992 was cleanly stopped using pg_ctl fast/wait. Ports8000/64887 closed. Shared reader8766/PID27216 remains for final code reading; unrelated research/label DBs and AGY were not stopped. See shutdown-verification.json. This is not an operating-system shutdown. Original PG/artifact files and new isolated restore-validation resources remain on this PC.
