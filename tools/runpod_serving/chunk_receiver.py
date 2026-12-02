"""Durable, idempotent MP4 part staging. Processing is forbidden until finalize succeeds."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import uuid


class UploadError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class ChunkReceiver:
    def __init__(self, root, ffprobe="ffprobe", max_bytes=4294967296, max_duration=1290):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.ffprobe = ffprobe
        self.max_bytes = max_bytes
        self.max_duration = max_duration
        self.lock = threading.RLock()

    def _dir(self, upload_id):
        try:
            return self.root / str(uuid.UUID(upload_id))
        except (ValueError, AttributeError):
            raise UploadError("invalid_upload_id")

    @staticmethod
    def _hash(path):
        h = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(65536), b""):
                h.update(block)
        return h.hexdigest()

    def _manifest(self, upload_id):
        d = self._dir(upload_id)
        if (d / "purged").exists():
            raise UploadError("upload_purged")
        try:
            return d, json.loads((d / "manifest.json").read_text())
        except FileNotFoundError:
            raise UploadError("upload_not_found")

    @staticmethod
    def _save(d, state):
        temp = d / ("manifest." + str(uuid.uuid4()) + ".tmp")
        try:
            with temp.open("x", encoding="utf-8") as f:
                json.dump(state, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, d / "manifest.json")
        finally:
            temp.unlink(missing_ok=True)

    def create(self, upload_id, size_bytes, sha256, chunk_bytes):
        if not isinstance(size_bytes, int) or not 0 < size_bytes <= self.max_bytes or not isinstance(chunk_bytes, int) or not 0 < chunk_bytes <= 16777216 or not isinstance(sha256, str) or len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            raise UploadError("invalid_upload")
        count = (size_bytes + chunk_bytes - 1) // chunk_bytes
        expected = dict(upload_id=str(uuid.UUID(upload_id)), size_bytes=size_bytes, sha256=sha256, chunk_bytes=chunk_bytes, part_count=count)
        with self.lock:
            d = self._dir(upload_id)
            if (d / "purged").exists():
                raise UploadError("upload_purged")
            if d.exists():
                _, old = self._manifest(upload_id)
                if any(old.get(k) != v for k, v in expected.items()):
                    raise UploadError("upload_conflict")
                return self.status(upload_id)
            d.mkdir()
            self._save(d, {**expected, "state": "receiving", "parts": {}})
            return self.status(upload_id)

    def status(self, upload_id):
        with self.lock:
            d, state = self._manifest(upload_id)
            # Accepted bytes were hashed before fsync and the manifest was atomically saved.
            # Avoid rehashing all preceding parts on every status poll; finalization rehashes all.
            verified = {}
            for index, sha in state["parts"].items():
                f = d / (index + ".part")
                expected = min(state["chunk_bytes"], state["size_bytes"] - int(index) * state["chunk_bytes"])
                if f.is_file() and f.stat().st_size == expected:
                    verified[index] = sha
            if verified != state["parts"]:
                state["parts"] = verified
                state["state"] = "receiving"
                self._save(d, state)
            return {**{k: state[k] for k in ("upload_id", "size_bytes", "sha256", "chunk_bytes", "part_count", "state")}, "parts": [{"index": int(i), "sha256": sha} for i, sha in sorted(verified.items(), key=lambda x: int(x[0]))]}

    def put(self, upload_id, index, body, sha256):
        with self.lock:
            d, state = self._manifest(upload_id)
            if state["state"] != "receiving":
                raise UploadError("upload_finalized")
            if not isinstance(index, int) or not 0 <= index < state["part_count"]:
                raise UploadError("invalid_part_index")
            expected = min(state["chunk_bytes"], state["size_bytes"] - index * state["chunk_bytes"])
            if len(body) != expected:
                raise UploadError("part_size_mismatch")
            actual = hashlib.sha256(body).hexdigest()
            if actual != sha256:
                raise UploadError("part_sha256_mismatch")
            key = str(index)
            prior = state["parts"].get(key)
            if prior:
                if prior != actual or self._hash(d / (key + ".part")) != actual:
                    raise UploadError("part_conflict")
                return False
            temp = d / (key + "." + str(uuid.uuid4()) + ".tmp")
            try:
                with temp.open("xb") as f:
                    f.write(body)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp, d / (key + ".part"))
                state["parts"][key] = actual
                self._save(d, state)
                return True
            finally:
                temp.unlink(missing_ok=True)

    def finalize(self, upload_id):
        with self.lock:
            d, state = self._manifest(upload_id)
            if state["state"] == "finalized":
                return self.status(upload_id)
            if len(state["parts"]) != state["part_count"]:
                raise UploadError("upload_incomplete")
            h = hashlib.sha256()
            for i in range(state["part_count"]):
                f = d / (str(i) + ".part")
                if not f.is_file() or f.stat().st_size != min(state["chunk_bytes"], state["size_bytes"] - i * state["chunk_bytes"]):
                    raise UploadError("upload_incomplete")
                if self._hash(f) != state["parts"].get(str(i)):
                    state["parts"].pop(str(i), None)
                    self._save(d, state)
                    raise UploadError("part_integrity_error")
                with f.open("rb") as src:
                    for block in iter(lambda: src.read(65536), b""):
                        h.update(block)
            if h.hexdigest() != state["sha256"]:
                raise UploadError("upload_sha256_mismatch")
            # A raw partial MP4 is never accepted as a complete recording. ffprobe must read
            # the complete concatenated bytes, including a non-faststart moov index at EOF.
            concat = "concat:" + "|".join(str(d / (str(i) + ".part")) for i in range(state["part_count"]))
            try:
                p = subprocess.run([self.ffprobe, "-v", "error", "-protocol_whitelist", "file,concat", "-show_entries", "format=duration:stream=codec_type", "-of", "json", concat], capture_output=True, timeout=30, check=True)
                probe = json.loads(p.stdout)
                duration = float(probe["format"]["duration"])
                if not 0 < duration <= self.max_duration or not any(x.get("codec_type") == "video" for x in probe.get("streams", [])):
                    raise ValueError("duration or video stream")
            except (subprocess.SubprocessError, ValueError, KeyError, OSError):
                raise UploadError("invalid_complete_media")
            state["duration_s"] = duration
            state["state"] = "finalized"
            self._save(d, state)
            return self.status(upload_id)

    def purge(self, upload_id):
        """Keep a tombstone so a delayed create/part retry cannot restore withdrawn media."""
        with self.lock:
            d = self._dir(upload_id)
            d.mkdir(exist_ok=True)
            marker = d / "purged"
            with marker.open("wb") as f:
                f.flush()
                os.fsync(f.fileno())
            for f in d.iterdir():
                if f != marker and f.is_file():
                    f.unlink()
            return {"upload_id": str(uuid.UUID(upload_id)), "state": "purged"}
