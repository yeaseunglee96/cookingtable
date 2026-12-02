// The MEDIA_API.md (MR !190) numbered-piece protocol end to end against a local fake server that resets one request midway.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import http from "node:http";
import { test } from "node:test";
import { uploadResumable } from "../src/lib/chunkcore";
import { httpTransport, PART_SHA_HEADER } from "../src/lib/chunkhttp";

const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");

test("numbered pieces over HTTP with piece hashes, a dropped request, then finalize", async () => {
  const data = new Uint8Array(300_000).map((_, i) => (i * 13) & 255);
  const store = new Map<number, Buffer>();
  let puts = 0, declared = "";
  const srv = http.createServer((q, s) => {
    const send = (code: number, o: object) => { s.writeHead(code, { "Content-Type": "application/json" }); s.end(JSON.stringify(o)); };
    const body: Buffer[] = [];
    q.on("data", (c) => body.push(c));
    q.on("end", () => {
      const b = Buffer.concat(body);
      if (q.method === "POST" && q.url === "/api/v1/uploads") {
        const j = JSON.parse(b.toString());
        if (j.size_bytes !== data.length) return send(400, {});
        declared = j.sha256;
        return send(201, { upload_id: "u1", chunk_bytes: 100_000, part_count: 3, parts: [], state: "receiving", input_ref: null });
      }
      if (q.method === "GET" && q.url === "/api/v1/uploads/u1") return send(200, { parts: [...store].map(([index, p]) => ({ index, offset: index * 100_000, size_bytes: p.length, sha256: sha(p) })) });
      const m = /^\/api\/v1\/uploads\/u1\/parts\/(\d+)$/.exec(q.url ?? "");
      if (q.method === "PUT" && m) {
        if (++puts === 2) { store.set(Number(m[1]), b); s.destroy(); return; } // stored, then the answer is lost
        if (q.headers[PART_SHA_HEADER.toLowerCase()] !== sha(b)) return send(422, {});
        const again = store.has(Number(m[1]));
        store.set(Number(m[1]), b);
        return send(again ? 200 : 201, { index: Number(m[1]) });
      }
      if (q.method === "POST" && q.url === "/api/v1/uploads/u1/finalize") {
        const all = Buffer.concat([...store.keys()].sort((x, y) => x - y).map((i) => store.get(i)!));
        return sha(all) === declared ? send(200, { upload_id: "u1", state: "finalized", input_ref: "media:u1", input: { sha256: sha(all) } }) : send(422, {});
      }
      send(404, {});
    });
  });
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
  const port = (srv.address() as { port: number }).port;
  const t = httpTransport((path, init) => fetch(`http://127.0.0.1:${port}/api${path}`, init));
  const r = await uploadResumable({ size: data.length, read: async (o, l) => data.slice(o, o + l) }, t, { wait: async () => {} });
  srv.close();
  assert.deepEqual(r.result, { upload_id: "u1", state: "finalized", input_ref: "media:u1", input: { sha256: sha(data) } });
  assert.equal(puts, 3);                                                   // the stored piece is read back from GET, not sent again
  assert.equal(r.retries, 1);
});

// S15P31E109-882: the server answers a refusal with {"error": {"code": ...}}; the code tells apart answers that share a status (413 too large / 413 quota)
test("a refused request keeps its status and the server's error code", async () => {
  const srv = http.createServer((q, s) => {
    q.resume();
    q.on("end", () => {
      const send = (code: number, body: string) => { s.writeHead(code, { "Content-Type": "application/json" }); s.end(body); };
      if (q.url === "/api/v1/uploads") return send(413, JSON.stringify({ error: { code: "media_retained_quota", message_key: "media_retained_quota", retryable: false } }));
      if (q.url === "/api/v1/uploads/u1") return send(404, JSON.stringify({ error: "not_found" }));      // the app service's older shape: a plain string
      if (q.url === "/api/v1/uploads/u1/finalize") return send(502, "<html>bad gateway</html>");        // a proxy's page: no code, still a status
      send(200, "{}");
    });
  });
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
  const port = (srv.address() as { port: number }).port;
  const t = httpTransport((path, init) => fetch(`http://127.0.0.1:${port}/api${path}`, init));
  try {
    await assert.rejects(t.create(10, "a".repeat(64)), (e: { status?: number; code?: string }) => e.status === 413 && e.code === "media_retained_quota");
    await assert.rejects(t.status("u1"), (e: { status?: number; code?: string }) => e.status === 404 && e.code === "not_found");
    await assert.rejects(t.finalize("u1"), (e: { status?: number; code?: string }) => e.status === 502 && e.code === undefined);
  } finally { srv.close(); }
});
